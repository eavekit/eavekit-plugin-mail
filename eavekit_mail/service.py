"""排队和发信。给别的插件用的三个函数 later、cancel、tell_owner 都不提交，由调用的一方提交。"""

import logging
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from sqlalchemy import delete, func, insert, select, update

from .store import queue as q

log = logging.getLogger("eavekit.mail")
MINUTE = 60_000
RETRY = [1, 5, 30, 120, 600]  # 第几次没发出去，等几分钟再试；用完就放弃
MANY = 10  # 一封里最多列几条
USE = "mail.letter"  # 加密的用途，定了不能改


def now_ms() -> int:
    return int(time.time() * 1000)


def line(text: str) -> str:
    return " ".join(text.split())[:200]


class Post:
    def __init__(self, kit):
        self.kit, self.stopped, self.last = kit, False, {}

    @property
    def vault(self):
        return self.kit.service("vault")

    def set(self, key: str):
        return self.kit.host.setting(f"mail_{key}")

    @property
    def on(self) -> bool:
        return bool(self.set("host") and self.set("from"))

    def later(self, db, key: str, to: str, subject: str, text: str, *, minutes: float = 0, stop: str = "") -> None:
        """排一封，过 minutes 分钟发。同一个 key 已经在排的不再排。stop 是退订地址。"""
        if self.on and to and not db.scalar(select(q.c.id).where(q.c.key == key)):
            sealed = {"to": self.vault.seal(USE, to), "text": self.vault.seal(USE, text)}
            db.execute(insert(q).values(key=key, subject=line(subject), stop=stop, after=now_ms() + int(minutes * MINUTE), **sealed))

    def cancel(self, db, key: str) -> bool:
        """还没发就撤掉，返回来没来得及。"""
        return db.execute(delete(q).where(q.c.key == key)).rowcount == 1

    def tell_owner(self, db, kind: str, subject: str, text: str) -> None:
        """给站长的提醒。同一类事攒在一封里，10 分钟内最多发一封。"""
        owner, key = self.set("owner"), f"owner {kind}"
        if not (self.on and owner):
            return
        if db.get_bind().dialect.name == "postgresql":  # 两件事同时来，排着队攒
            db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(f"mail {kind}", 0))))
        row = db.execute(select(q).where(q.c.key == key).with_for_update()).first()
        if not row:
            wait = (self.last.get(kind, 0) - now_ms()) / MINUTE + 10
            return self.later(db, key, owner, subject, text, minutes=max(1, wait))
        new = {"count": row.count + 1}
        if row.count < MANY:
            try:
                text = f"{self.vault.open(USE, row.text)}\n\n{text}"
            except ValueError:  # 前面攒的读不出来了，这一条还是要发
                new["to"] = self.vault.seal(USE, owner)
            new["text"] = self.vault.seal(USE, text)
        db.execute(update(q).where(q.c.id == row.id).values(**new))

    def stuck(self, db) -> int:
        return db.scalar(select(func.count()).select_from(q).where(q.c.tries >= 3))

    # ---------- 往外发 ----------
    def run(self) -> None:
        """后台每分钟调一次。连邮箱服务器的时候不占数据库连接。"""
        while self.on and not self.stopped and (letter := self.take()):
            try:
                self.send(letter)
            except Exception as e:  # 不把收件人写进日志
                log.warning("邮件没发出去，第 %s 次：%s", letter.tries + 1, type(e).__name__)
                if letter.tries < len(RETRY):
                    continue
            with self.kit.host.background() as db:
                db.execute(delete(q).where(q.c.id == letter.id))
                db.commit()

    def take(self):
        """取一封到时间的，先把下次重试的时间写好再去发，发到一半断电也只会晚一点。"""
        with self.kit.host.background() as db:
            row = db.execute(select(q).where(q.c.after <= now_ms()).order_by(q.c.after).limit(1).with_for_update()).first()
            if row:
                new = {"after": now_ms() + RETRY[min(row.tries, len(RETRY) - 1)] * MINUTE, "tries": row.tries + 1}
                if row.key.startswith("owner "):  # 让出名字，正在发的时候又来了新的就另起一封
                    self.last[row.key.removeprefix("owner ")] = now_ms()
                    new["key"] = f"sending {row.id}"
                db.execute(update(q).where(q.c.id == row.id).values(**new))
                db.commit()
        return row

    def send(self, letter) -> None:
        text = self.vault.open(USE, letter.text)
        host, port, user, password, sender, name = (self.set(k) for k in ("host", "port", "user", "password", "from", "name"))
        if letter.count > MANY:
            text += f"\n\n另外还有 {letter.count - MANY} 条。"
        mail = EmailMessage()
        mail["From"], mail["To"], mail["Subject"] = formataddr((name, sender)), self.vault.open(USE, letter.to), letter.subject
        mail["Message-ID"], mail["Auto-Submitted"] = make_msgid(domain=sender.rpartition("@")[2]), "auto-generated"
        if letter.stop:
            mail["List-Unsubscribe"], mail["List-Unsubscribe-Post"] = f"<{letter.stop}>", "List-Unsubscribe=One-Click"
            text += f"\n\n不想再收到，点这里：{letter.stop}"
        mail.set_content(text)
        safe, local = ssl.create_default_context(), host in ("127.0.0.1", "localhost")
        with smtplib.SMTP_SSL(host, port, timeout=20, context=safe) if port == 465 else smtplib.SMTP(host, port, timeout=20) as server:
            if port != 465 and not local:
                server.starttls(context=safe)
            if user:
                server.login(user, password)
            server.send_message(mail)
