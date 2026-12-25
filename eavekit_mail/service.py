"""排队和发信。给别的插件用的 later、cancel、tell_owner 都不提交，由调用的一方提交；now 在提交以后调。"""

import logging
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from eavekit import Refuse
from sqlalchemy import delete, func, insert, select, true, update

from .boxes import BOXES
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


def said(e: Exception) -> str:
    """服务器的原话，只拿来认是哪种毛病，里面可能有地址，不给人看也不进日志。"""
    each = e.recipients.values() if isinstance(e, smtplib.SMTPRecipientsRefused) else [(getattr(e, "smtp_code", 0), getattr(e, "smtp_error", b""))]
    return " ".join(f"{code} {text.decode(errors='replace') if isinstance(text, bytes) else text}" for code, text in each).lower()


def too_many(e: Exception) -> bool:
    return isinstance(e, smtplib.SMTPException) and any(word in said(e) for word in ("frequen", "too many", "rate limit", "sending limit", "sending quota", "频率", "超过限制"))


def reason(e: Exception, box=None) -> str:
    """给站长看的原因，不带地址和服务器的原话。box 是选的那家邮箱。"""
    if too_many(e):
        return "发得太多太快，邮箱服务器先拦下了，过一会儿再试"
    if isinstance(e, smtplib.SMTPAuthenticationError):
        if "5.7.139" in said(e) or "basic authentication is disabled" in said(e):
            return "这家邮箱不再收密码登录，要换一家"
        more = f"。密码在这里拿：{box.password}" + (f"。{box.refused}" if box.refused else "") if box else ""
        return f"邮箱服务器不认这个账号或授权码{more}"
    says = (  # SMTPException 和 SSLError 都算 OSError，所以 OSError 放最后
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

    @property
    def box(self):
        """选的那家邮箱，自定义时是 None"""
        return BOXES.get(self.kit.host.setting("mail_box"))

    def set(self, key: str):
        value, box = self.kit.host.setting(f"mail_{key}"), self.box
        if not box:
            return value
        if key in ("host", "port"):
            return getattr(box, key)
        if key == "from":
            return value or self.set("user")
        if key in ("user", "password"):  # 从网页上抄来的常带空格，谷歌的还是分成四段显示的
            return "".join((value or "").split())
        return value

    @property
    def on(self) -> bool:
        return all(self.set(key) for key in ("host", "from", *(("user", "password") if self.box else ())))

    def later(self, db, key: str, to: str, subject: str, text: str, *, minutes: float = 0, stop: str = "") -> None:
        """排一封，过 minutes 分钟发。同一个 key 已经在排的不再排。stop 是退订地址。"""
        if self.on and to and not db.scalar(select(q.c.id).where(q.c.key == key)):
            sealed = {"to": self.vault.seal(USE, to), "text": self.vault.seal(USE, text)}
            db.execute(insert(q).values(key=key, subject=line(subject), stop=stop, after=now_ms() + int(minutes * MINUTE), **sealed))

    def now(self, key: str) -> None:
        """这封不等下一轮，马上发，例如验证码。排好并且提交以后，放在后台任务里调。没成就留在队列里，照常重试。"""
        if self.on and not self.stopped and (letter := self.take(key)):
            line = Line(self.set)
            try:
                self.deliver(line, letter)
            finally:
                line.close()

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
            raise Refuse(f"先填好{'账号、密码' if self.box else '邮箱服务器、从哪个地址发'}和站长的邮箱", 422)
        line = Line(self.set)
        try:
            line.send(self.write(self.set("owner"), "试一封", "收到这封，说明发信的设置是对的。"))
        except Exception as e:
            log.warning("试发没成：%s", type(e).__name__)
            raise Refuse(reason(e, self.box), 502) from None
        finally:
            line.close()

    # ---------- 往外发 ----------
    def run(self) -> None:
        """后台每分钟调一次。一轮里共用一个连接，连着的时候不占数据库连接。"""
        line = Line(self.set)
        try:
            while self.on and not self.stopped and (letter := self.take()):
                if not self.deliver(line, letter):
                    break  # 嫌发得太多，这一轮别再撞了
        finally:
            line.close()

    def deliver(self, line, letter) -> bool:
        """发一封，记下结果。返回这一轮还能不能接着发。"""
        try:
            line.send(self.compose(letter))
        except Exception as e:  # 不把收件人写进日志
            line.close()
            log.warning("邮件没发出去，第 %s 次：%s", letter.tries + 1, type(e).__name__)
            if letter.tries < len(RETRY):
                self.finish(update(q).where(q.c.id == letter.id).values(error=reason(e, self.box)))
                return not too_many(e)
        self.finish(delete(q).where(q.c.id == letter.id))
        return True

    def finish(self, what) -> None:
        with self.kit.host.background() as db:
            db.execute(what)
            db.commit()

    def take(self, key: str = ""):
        """取一封到时间的，给了 key 就只取那一封。先把下次重试的时间写好再去发，发到一半断电也只会晚一点。"""
        with self.kit.host.background() as db:
            row = db.execute(select(q).where(q.c.after <= now_ms(), q.c.key == key if key else true()).order_by(q.c.after).limit(1).with_for_update()).first()
            if row:
                new = {"after": now_ms() + RETRY[min(row.tries, len(RETRY) - 1)] * MINUTE, "tries": row.tries + 1}
                if row.key.startswith("owner "):  # 让出名字，正在发的时候又来了新的就另起一封
                    self.last[row.key.removeprefix("owner ")] = now_ms()
                    new["key"] = f"sending {row.id}"
                mine = db.execute(update(q).where(q.c.id == row.id, q.c.after == row.after).values(**new)).rowcount
                db.commit()
                if not mine:  # now 和每分钟那一轮同时看上这封，别人先拿走了
                    return self.take(key)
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
                try:
                    server.login(user, password)
                except UnicodeEncodeError:  # 密码里混进了中文或全角的字，协议发不出去
                    raise smtplib.SMTPAuthenticationError(535, b"") from None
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
