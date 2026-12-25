from typing import Annotated, Any

from eavekit import Refuse
from fastapi import APIRouter
from fastapi import Path as InPath
from sqlalchemy.orm import Session

from .boxes import BOXES, CHECKED
from .service import Post

Lid = Annotated[str, InPath(max_length=32, pattern="^[0-9a-f]+$")]


def build(kit, post: Post) -> APIRouter:
    api, host = APIRouter(prefix="/admin/mail"), kit.host
    Db = Annotated[Session, host.db()]
    Me = Annotated[Any, host.user("mail:manage")]

    def found(ok) -> None:
        if not ok:
            raise Refuse("这封已经发完或者撤掉了，刷新看看", 409)

    @api.get("")
    def queue(me: Me, db: Db):
        """等着发的，不给收件人和正文"""
        return {"on": post.on, "items": post.waiting(db)}

    @api.get("/boxes")
    def boxes(me: Me):
        """能直接选的邮箱，和密码在哪里拿"""
        return {"checked": CHECKED, "items": [{"name": name, **vars(box)} for name, box in BOXES.items()]}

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
