from typing import Annotated, Any

from eavekit import Refuse, i18n
from fastapi import APIRouter
from fastapi import Path as InPath
from sqlalchemy.orm import Session

from .boxes import BOXES, CHECKED
from .service import Post
from .text import T

Lid = Annotated[str, InPath(max_length=32, pattern="^[0-9a-f]+$")]


def build(kit, post: Post) -> APIRouter:
    api, host = APIRouter(prefix="/admin/mail"), kit.host
    Db = Annotated[Session, host.db()]
    Me = Annotated[Any, host.user("mail:manage")]

    def found(ok) -> None:
        if not ok:
            raise Refuse(T("gone"), 409)

    @api.get("")
    def queue(me: Me, db: Db):
        """等着发的，不给收件人和正文"""
        return {"on": post.on, "items": i18n.local(post.waiting(db))}

    @api.get("/boxes")
    def boxes(me: Me):
        """能直接选的邮箱，和密码在哪里拿"""
        return {"checked": CHECKED, "items": i18n.local([{"name": box.title, **vars(box)} for box in BOXES.values()])}

    @api.post("/test")
    def test(me: Me, db: Db):
        """马上给站长发一封试试，没成就说原因"""
        host.release(db)  # 连邮箱服务器可能很慢
        post.test()
        return {"ok": True}

    @api.post("/{lid}/again")
    def again(lid: Lid, me: Me, db: Db):
        """不等了，下一轮就发"""
        found(post.again(db, lid))
        db.commit()
        return {"ok": True}

    @api.post("/{lid}/drop")
    def drop(lid: Lid, me: Me, db: Db):
        """不发了"""
        found(post.drop(db, lid))
        host.audit(db, me, "mail.drop")
        db.commit()
        return {"ok": True}

    return api
