import pytest
from eavekit import check
from fakepost import fake_post
from sqlalchemy import func, select, update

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
