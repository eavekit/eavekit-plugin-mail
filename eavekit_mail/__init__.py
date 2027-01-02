"""邮件：先排队，每分钟发一轮。给别的插件提供能力 mail。声明和接线放这里，表在 store.py，做事的在 service.py。"""

from eavekit import Permission, Plugin, Setting, Task

from . import store
from .api import build
from .boxes import BOXES, OWN
from .service import Post
from .text import T


class Mail(Plugin):
    name = "mail"
    title = "邮件"
    tags = ("通知",)
    protocol = "0.1"
    version = "0.2.10"
    project = "eavekit/eavekit-plugin-mail"
    depends = ("eavekit/eavekit-plugin-safety >=0.1,<0.2",)
    needs = ("vault",)
    provides = ("mail",)
    metadata = store.meta
    sealed = (("mail_queue", "to", "mail.letter"), ("mail_queue", "text", "mail.letter"))
    permissions = (Permission("mail:manage", T("perm.manage"), T("plugin.title")),)
    settings = (
        Setting("mail_box", T("set.box"), OWN, T("set.box.help"), choices=(OWN, *BOXES), careful=True,
                labels={OWN: T("box.own"), **{name: box.title for name, box in BOXES.items()}}),
        Setting("mail_host", T("set.host"), "", T("set.host.help"), careful=True),
        Setting("mail_port", T("set.port"), 465, T("set.port.help"), least=1, most=65535, careful=True),
        Setting("mail_user", T("set.user"), "", careful=True),
        Setting("mail_password", T("set.password"), "", T("set.password.help"), secret=True, careful=True),
        Setting("mail_from", T("set.from"), "", T("set.from.help")),
        Setting("mail_name", T("set.name"), ""),
        Setting("mail_owner", T("set.owner"), "", T("set.owner.help"), careful=True),
    )
    tasks = (Task("发送邮件", "send", 1, last=True, title=T("task.send")),)  # 同一轮里别的任务刚排的，也一起发
    slots = {"monitor.checks": "troubles"}

    def setup(self, kit):
        self.kit, self.post = kit, Post(kit)
        kit.provide("mail", self.post)

    def start(self):
        self.post.stopped = False

    def stop(self):
        self.post.stopped = True  # 正在发的那封发完就停，剩下的留在队列里

    def send(self, db):
        self.kit.host.release(db)  # 连邮箱服务器可能很慢，先把数据库连接还掉
        self.post.run()

    def routers(self):
        return [build(self.kit, self.post)]

    def troubles(self, db):
        stuck = self.post.stuck(db)
        return {"mail stuck": T("stuck", n=stuck)} if stuck else {}
