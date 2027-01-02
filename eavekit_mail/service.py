"""排队和发信。给别的插件用的 later、cancel、tell_owner 都不提交，由调用的一方提交；now 在提交以后调。"""

import logging
import smtplib
import ssl
import time
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from eavekit import Refuse, i18n, sql
from eavekit.i18n import again, told
from sqlalchemy import delete, func, insert, select, true, update

from .boxes import BOXES
from .store import queue as q
from .text import T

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


LIMITED = "frequen", "too many", "rate limit", "sending limit", "sending quota", "频率", "超过限制"  # i18n: 服务器的原话


def too_many(e: Exception) -> bool:
    return isinstance(e, smtplib.SMTPException) and any(word in said(e) for word in LIMITED)


def reason(e: Exception, box=None) -> str:
    """给站长看的原因，不带地址和服务器的原话。box 是选的那家邮箱。"""
    if too_many(e):
        return T("limited")
    if isinstance(e, smtplib.SMTPAuthenticationError):
        if "5.7.139" in said(e) or "basic authentication is disabled" in said(e):
            return T("no.password")
        if not box:
            return T("auth")
        return T("auth.more", where=box.password, more=box.refused) if box.refused else T("auth.where", where=box.password)
    says = (  # SMTPException 和 SSLError 都算 OSError，所以 OSError 放最后
        (smtplib.SMTPSenderRefused, T("sender")),
        (smtplib.SMTPRecipientsRefused, T("recipient")),
        (smtplib.SMTPException, T("rejected")),
        (ssl.SSLError, T("tls")),
        (OSError, T("connect")),
        (ValueError, T("unreadable")),
    )
    return next((text for kind, text in says if isinstance(e, kind)), T("failed"))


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

    def later(self, db, key: str, to: str, subject: str, text: str, *, minutes: float = 0, stop: str = "", lang: str = "") -> None:
        """排一封，过 minutes 分钟发。同一个 key 已经在排的不再排。stop 是退订地址。

        lang 是收件人的语言，标题和正文能换语言的就换成它，不给就用站点的第一种。只有中文的照发。"""
        if self.on and to and not db.scalar(select(q.c.id).where(q.c.key == key)):
            lang = lang or (self.kit.host.languages[0] if isinstance(text, i18n.Text) else "")
            subject, text = i18n.local((subject, text), lang) if lang else (subject, text)
            sealed = {"to": self.vault.seal(USE, to), "text": self.vault.seal(USE, text)}
            db.execute(insert(q).values(key=key, subject=line(subject), stop=stop, lang=lang or None, after=now_ms() + int(minutes * MINUTE), **sealed))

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

    def tell_owner(self, db, kind: str, subject: str, text: str, *, lang: str = "") -> None:
        """给站长的提醒。同一类事攒在一封里，10 分钟内最多发一封。

        lang 是收件人的语言，不给就用站点的第一种。标题和正文已经换好语言的也要给，“另外还有几条”照它写。"""
        owner, key = self.set("owner"), f"owner {kind}"
        lang = lang or self.kit.host.languages[0]
        if not (self.on and owner):
            return
        sql.lock(db, f"mail {kind}")  # 两件事同时来，排着队攒
        row = db.execute(select(q).where(q.c.key == key).with_for_update()).first()
        if not row:
            wait = (self.last.get(kind, 0) - now_ms()) / MINUTE + 10
            return self.later(db, key, owner, subject, text, minutes=max(1, wait), lang=lang)
        new, text = {"count": row.count + 1, "lang": lang}, i18n.local(text, lang)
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
        cols = q.c.id, q.c.subject, q.c.count, q.c.tries, q.c.after, q.c.error, q.c.said
        return [{"id": r.id, "subject": r.subject, "count": r.count, "tries": r.tries, "after": r.after, "error": again(r.error or "", r.said)}
                for r in db.execute(select(*cols).order_by(q.c.after))]

    def again(self, db, lid: str) -> bool:
        return db.execute(update(q).where(q.c.id == lid).values(after=0)).rowcount == 1

    def drop(self, db, lid: str) -> bool:
        return db.execute(delete(q).where(q.c.id == lid)).rowcount == 1

    def test(self) -> None:
        """现在就给站长发一封。没成抛 Refuse，写明原因。"""
        if not (self.on and self.set("owner")):
            raise Refuse(T("fill.box") if self.box else T("fill.own"), 422)
        line = Line(self.set)
        try:
            line.send(self.write(self.set("owner"), i18n.local(T("test.subject")), i18n.local(T("test.text"))))
        except Exception as e:
            log.warning("测试邮件发送失败：%s", type(e).__name__)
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
                why = reason(e, self.box)
                self.finish(update(q).where(q.c.id == letter.id).values(error=why, said=told(why)))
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
        text, lang = self.vault.open(USE, letter.text), letter.lang or i18n.SOURCE
        if letter.count > MANY:
            text += "\n\n" + T("more", n=letter.count - MANY).to(lang)
        if letter.stop:
            text += "\n\n" + T("stop", link=letter.stop).to(lang)
        return self.write(self.vault.open(USE, letter.to), letter.subject, text, letter.stop)

    def write(self, to: str, subject: str, text: str, stop: str = "") -> EmailMessage:
        mail, sender = EmailMessage(), self.set("from")
        mail["From"], mail["To"], mail["Subject"] = formataddr((self.set("name"), sender)), to, subject
        mail["Message-ID"], mail["Auto-Submitted"] = make_msgid(domain=sender.rpartition("@")[2]), "auto-generated"
        if stop:
            mail["List-Unsubscribe"], mail["List-Unsubscribe-Post"] = f"<{stop}>", "List-Unsubscribe=One-Click"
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
