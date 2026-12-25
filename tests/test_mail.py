import smtplib
import ssl

import pytest
from eavekit import Kit, check
from fakepost import fake_post
from safe import Safe
from sqlalchemy import func, select, text, update

from eavekit_mail import Mail
from eavekit_mail.service import reason
from eavekit_mail.store import queue as q


@pytest.fixture
def post(site):
    with fake_post() as server:
        site.stored |= {"mail_host": "127.0.0.1", "mail_port": server.server_address[1], "mail_from": "blog@example.com", "mail_owner": "me@example.com"}
        yield server


@pytest.fixture
def mail(kit, site):
    """像别的插件那样用，每次自己提交。"""

    class Use:
        def __getattr__(self, how):
            def call(*args, **more):
                with site.session() as db:
                    got = getattr(kit.service("mail"), how)(db, *args, **more)
                    db.commit()
                    return got

            return call

        def deliver(self, minutes=0):
            """假装过了几分钟，然后发一轮。"""
            with site.session() as db:
                db.execute(update(q).values(after=q.c.after - minutes * 60_000))
                db.commit()
            kit.service("mail").last = {k: v - minutes * 60_000 for k, v in kit.service("mail").last.items()}
            with site.session() as db:
                kit.plugins[1].send(db)

        def waiting(self):
            with site.session() as db:
                return db.scalar(select(func.count()).select_from(q))

    return Use()


def test_to_someone(post, mail):
    mail.later("reply 1", "a@example.com", "小乙 回复了你", "我来回", minutes=5, stop="https://example.com/stop")
    mail.later("reply 1", "a@example.com", "同一件事", "不再排")
    mail.deliver(4)
    assert not post.box
    mail.deliver(1)
    (got,) = post.box
    assert got["to"] == "a@example.com" and "我来回" in got.get_content() and got["list-unsubscribe"] == "<https://example.com/stop>"
    assert mail.waiting() == 0


def test_cancel_in_time(post, mail):
    mail.later("k", "a@example.com", "标题", "正文", minutes=5)
    assert mail.cancel("k") and not mail.cancel("k")
    mail.deliver(60)
    assert not post.box


def test_owner_gets_one_letter_for_many_things(post, mail):
    for i in range(12):
        mail.tell_owner("comments", "有新评论", f"第 {i} 条。")
    mail.deliver()
    assert not post.box  # 先攒着
    mail.deliver(10)
    body = post.box[0].get_content()
    assert len(post.box) == 1 and "第 0 条" in body and "第 9 条" in body and "第 10 条" not in body and "另外还有 2 条" in body
    mail.tell_owner("comments", "有新评论", "刚发完又来一条")
    mail.deliver(5)
    assert len(post.box) == 1  # 10 分钟内不发第二封
    mail.deliver(6)
    assert len(post.box) == 2 and mail.waiting() == 0


def test_unreadable_letter_does_not_block_the_next(post, mail, site):
    mail.tell_owner("alerts", "有问题", "第一件")
    with site.session() as db:
        db.execute(update(q).values(text="坏了", to="坏了"))
        db.commit()
    mail.tell_owner("alerts", "有问题", "第二件")
    mail.deliver(10)
    assert "第二件" in post.box[0].get_content()


def test_server_down_then_up(post, mail, site, kit, caplog):
    mail.tell_owner("comments", "有新评论", "等着")
    post.broken = True
    mail.deliver(10)
    assert mail.waiting() == 1 and "example.com" not in caplog.text
    with site.session() as db:
        assert "me@example.com" not in str(db.execute(select(q)).all())
    post.broken = False
    mail.deliver()
    assert not post.box  # 过一会儿才重试
    mail.deliver(1)
    assert len(post.box) == 1 and mail.waiting() == 0


def test_stuck_then_gives_up(post, mail, site, kit):
    mail.tell_owner("comments", "有新评论", "发不出去")
    post.broken = True
    for n in range(6):
        mail.deliver(600)
        if n == 2:
            with site.session() as db:
                found = dict(kit.slot("monitor.checks", db))["mail"]
    assert "1 封" in found["mail stuck"] and mail.waiting() == 0


def test_header_cannot_be_forged(post, mail):
    mail.later("k", "b@example.com", "坏\r\nBcc: all@example.com", "正文")
    mail.deliver()
    assert post.box[0]["bcc"] is None


def test_off_until_set_up(mail, site):
    mail.later("k", "b@example.com", "标题", "正文")
    mail.tell_owner("comments", "标题", "正文")
    site.stored |= {"mail_host": "127.0.0.1", "mail_from": "blog@example.com"}
    mail.tell_owner("comments", "标题", "正文")  # 没写站长的邮箱
    assert mail.waiting() == 0


def test_stopped_keeps_the_queue(post, mail, kit):
    mail.later("k", "b@example.com", "标题", "正文")
    kit.stop()
    mail.deliver()
    assert mail.waiting() == 1
    kit.start()
    mail.deliver()
    assert len(post.box) == 1


def test_functions_do_not_commit(post, kit, site):
    """给别的插件用的函数，提交由调用的一方来。"""
    it = kit.service("mail")
    with site.session() as db, check.no_commit(db):
        it.later(db, "k", "a@example.com", "标题", "正文")
        it.tell_owner(db, "x", "标题", "正文")
        assert it.cancel(db, "k")


def test_one_connection_for_a_round(post, mail):
    for i in range(5):
        mail.later(f"k{i}", "a@example.com", f"第 {i} 封", "正文")
    mail.deliver()
    assert len(post.box) == 5 and post.lines == 1


def test_server_that_takes_a_few_at_a_time(post, mail):
    """对方中途挂断就换个连接接着发，不算没发出去，也不会多发。"""
    post.most = 2
    for i in range(5):
        mail.later(f"k{i}", "a@example.com", f"第 {i} 封", "正文")
    mail.deliver()
    assert sorted(m["subject"] for m in post.box) == [f"第 {i} 封" for i in range(5)] and post.lines == 3 and mail.waiting() == 0


def test_queue_page(post, mail, client):
    mail.later("k", "someone@example.com", "标题", "不能给人看的正文")
    post.broken = True
    mail.deliver()
    got = client.get("/admin/mail")
    (item,) = got.json()["items"]
    assert got.json()["on"] and item["subject"] == "标题" and item["tries"] == 1 and item["error"] == "邮箱服务器没有收下"
    assert "someone" not in got.text and "正文" not in got.text
    post.broken = False
    assert client.post(f"/admin/mail/{item['id']}/again").json() == {"ok": True}
    mail.deliver()
    assert len(post.box) == 1 and client.post(f"/admin/mail/{item['id']}/again").status_code == 409


def test_drop_from_the_queue(post, mail, client):
    mail.later("k", "a@example.com", "标题", "正文", minutes=5)
    url = f"/admin/mail/{client.get('/admin/mail').json()['items'][0]['id']}/drop"
    assert [client.post(url).status_code for _ in range(2)] == [200, 409] and mail.waiting() == 0


def test_try_one(post, client, site):
    assert client.post("/admin/mail/test").json() == {"ok": True} and post.box[0]["to"] == "me@example.com"
    post.broken = True
    assert client.post("/admin/mail/test").json()["detail"] == "邮箱服务器没有收下"
    post.shutdown()
    post.server_close()
    assert client.post("/admin/mail/test").json()["detail"] == "连不上邮箱服务器"
    site.stored["mail_owner"] = ""
    assert client.post("/admin/mail/test").status_code == 422


def test_reasons_say_what_to_fix():
    assert "授权码" in reason(smtplib.SMTPAuthenticationError(535, b"me@example.com bad"))
    assert "端口" in reason(ssl.SSLError("x")) and "连不上" in reason(TimeoutError()) and "日志" in reason(KeyError("me@example.com"))


@pytest.mark.parametrize("can,status", [(None, 401), ("", 403), ("mail:manage", 200)])
def test_who_may(client, can, status):
    del client.headers["x-can"]
    head = {} if can is None else {"x-can": can}
    assert client.get("/admin/mail", headers=head).status_code == status
    if status != 200:
        assert {client.post(f"/admin/mail/{what}", headers=head).status_code for what in ("test", "a/again", "a/drop")} == {status}


def test_old_queue_goes_on(site):
    """0.1.0 排着队的信，升上来照样发。"""
    with site.session() as db:
        db.execute(text('CREATE TABLE mail_queue (id VARCHAR(32) PRIMARY KEY, key VARCHAR(80) NOT NULL UNIQUE, "to" TEXT NOT NULL, subject VARCHAR(200) NOT NULL, '
                        "text TEXT NOT NULL, stop VARCHAR(300) NOT NULL, count BIGINT NOT NULL, tries BIGINT NOT NULL, after BIGINT NOT NULL)"))
        db.commit()
    kit = Kit(site, [Safe(), Mail()])
    vault = kit.service("vault")
    with site.session() as db:
        sealed = {"to": vault.seal("mail.letter", "a@example.com"), "text": vault.seal("mail.letter", "旧的")}
        db.execute(text("INSERT INTO mail_queue VALUES ('a', 'k', :to, '标题', :text, '', 1, 0, 1)"), sealed)
        db.commit()
    kit.prepare()
    with fake_post() as server:
        site.stored |= {"mail_host": "127.0.0.1", "mail_port": server.server_address[1], "mail_from": "blog@example.com"}
        kit.service("mail").run()
        assert "旧的" in server.box[0].get_content()
