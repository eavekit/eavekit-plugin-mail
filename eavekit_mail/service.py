"""排队和发信。给别的插件用的三个函数 later、cancel、tell_owner 都不提交，由调用的一方提交。"""

import logging
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from eavekit import Refuse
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


def reason(e: Exception) -> str:
    """给站长看的原因，不带地址和服务器的原话。"""
    says = (  # SMTPException 和 SSLError 都算 OSError，所以 OSError 放最后
        (smtplib.SMTPAuthenticationError, "邮箱服务器不认这个账号或授权码"),
        (smtplib.SMTPSenderRefused, "邮箱服务器不让用这个地址发，多半要和登录的账号一样"),
        (smtplib.SMTPRecipientsRefused, "收件地址被退回"),
        (smtplib.SMTPException, "邮箱服务器没有收下"),
        (ssl.SSLError, "加密连接没连成，看看端口对不对"),
        (OSError, "连不上邮箱服务器"),
        (ValueError, "信的内容读不出来，撤掉它"),
    )
    return next((text for kind, text in says if isinstance(e, kind)), "没发出去，看看日志")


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

    # ---------- 给站长看的 ----------
    def waiting(self, db) -> list[dict]:
        cols = q.c.id, q.c.subject, q.c.count, q.c.tries, q.c.after, q.c.error
        return [{**r._mapping, "error": r.error or ""} for r in db.execute(select(*cols).order_by(q.c.after))]

    def again(self, db, lid: str) -> bool:
        return db.execute(update(q).where(q.c.id == lid).values(after=0)).rowcount == 1

    def drop(self, db, lid: str) -> bool:
        return db.execute(delete(q).where(q.c.id == lid)).rowcount == 1

    def test(self) -> None:
        """现在就给站长发一封。没成抛 Refuse，写明原因。"""
        if not (self.on and self.set("owner")):
            raise Refuse("先填好邮箱服务器、从哪个地址发和站长的邮箱", 422)
        line = Line(self.set)
        try:
            line.send(self.write(self.set("owner"), "试一封", "收到这封，说明发信的设置是对的。"))
        except Exception as e:
            log.warning("试发没成：%s", type(e).__name__)
            raise Refuse(reason(e), 502) from None
        finally:
            line.close()

    # ---------- 往外发 ----------
    def run(self) -> None:
        """后台每分钟调一次。一轮里共用一个连接，连着的时候不占数据库连接。"""
        line = Line(self.set)
        try:
            while self.on and not self.stopped and (letter := self.take()):
                try:
                    line.send(self.compose(letter))
                except Exception as e:  # 不把收件人写进日志
                    line.close()
                    log.warning("邮件没发出去，第 %s 次：%s", letter.tries + 1, type(e).__name__)
                    if letter.tries < len(RETRY):
                        self.finish(update(q).where(q.c.id == letter.id).values(error=reason(e)))
                        continue
                self.finish(delete(q).where(q.c.id == letter.id))
        finally:
            line.close()

    def finish(self, what) -> None:
        with self.kit.host.background() as db:
            db.execute(what)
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

    def compose(self, letter) -> EmailMessage:
        text = self.vault.open(USE, letter.text)
        if letter.count > MANY:
            text += f"\n\n另外还有 {letter.count - MANY} 条。"
        return self.write(self.vault.open(USE, letter.to), letter.subject, text, letter.stop)

    def write(self, to: str, subject: str, text: str, stop: str = "") -> EmailMessage:
        mail, sender = EmailMessage(), self.set("from")
        mail["From"], mail["To"], mail["Subject"] = formataddr((self.set("name"), sender)), to, subject
        mail["Message-ID"], mail["Auto-Submitted"] = make_msgid(domain=sender.rpartition("@")[2]), "auto-generated"
        if stop:
            mail["List-Unsubscribe"], mail["List-Unsubscribe-Post"] = f"<{stop}>", "List-Unsubscribe=One-Click"
            text += f"\n\n不想再收到，点这里：{stop}"
        mail.set_content(text)
        return mail


class Line:
    """和邮箱服务器的一个连接，用到才连，一轮里接着用。"""

    def __init__(self, get):
        self.get, self.server = get, None

    def send(self, mail: EmailMessage) -> None:
        if self.server:
            try:
                self.server.send_message(mail)
                return
            except smtplib.SMTPException:  # 有的服务器一个连接只收几封，换个新的再试一次
                self.close()
        self.server = self.open()
        self.server.send_message(mail)

    def open(self) -> smtplib.SMTP:
        host, port, user, password = (self.get(k) for k in ("host", "port", "user", "password"))
        safe, local = ssl.create_default_context(), host in ("127.0.0.1", "localhost")
        server = smtplib.SMTP_SSL(host, port, timeout=20, context=safe) if port == 465 else smtplib.SMTP(host, port, timeout=20)
        try:
            if port != 465 and not local:
                server.starttls(context=safe)
            if user:
                server.login(user, password)
        except BaseException:
            server.close()
            raise
        return server

    def close(self) -> None:
        server, self.server = self.server, None
        if server:
            try:
                server.quit()
            except (OSError, smtplib.SMTPException):
                server.close()
