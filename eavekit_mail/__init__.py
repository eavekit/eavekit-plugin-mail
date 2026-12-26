"""邮件：先排队，每分钟发一轮。给别的插件提供能力 mail。声明和接线放这里，表在 store.py，做事的在 service.py。"""

from eavekit import Permission, Plugin, Setting, Task

from . import store
from .api import build
from .boxes import BOXES, OWN
from .service import Post


class Mail(Plugin):
    name = "mail"
    title = "邮件"
    tags = ("通知",)
    protocol = "0.1"
    version = "0.2.8"
    project = "eavekit/eavekit-plugin-mail"
    depends = ("eavekit/eavekit-plugin-safety >=0.1,<0.2",)
    needs = ("vault",)
    provides = ("mail",)
    metadata = store.meta
    sealed = (("mail_queue", "to", "mail.letter"), ("mail_queue", "text", "mail.letter"))
    permissions = (Permission("mail:manage", "管理发件队列", "邮件"),)
    settings = (
        Setting("mail_box", "邮箱服务商", OWN, "选择服务商后，无需填写服务器和端口", choices=(OWN, *BOXES), careful=True),
        Setting("mail_host", "邮箱服务器", "", "仅“自定义”时需要填写；留空则不发送邮件", careful=True),
        Setting("mail_port", "端口", 465, "仅“自定义”时需要填写。465 端口使用 SSL/TLS，其他端口使用 STARTTLS", least=1, most=65535, careful=True),
        Setting("mail_user", "邮箱账号", "", careful=True),
        Setting("mail_password", "密码或授权码", "", "加密保存，不会显示", secret=True, careful=True),
        Setting("mail_from", "发件地址", "", "选择服务商时可留空，默认使用邮箱账号；“自定义”时留空则不发送邮件"),
        Setting("mail_name", "发件人名称", ""),
        Setting("mail_owner", "站长的邮箱", "", "留空则不向站长发送", careful=True),
    )
    tasks = (Task("发邮件", "send", 1, last=True),)  # 同一轮里别的任务刚排的，也一起发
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
        return {"mail stuck": f"有 {stuck} 封邮件发送失败，请检查邮箱设置"} if stuck else {}
