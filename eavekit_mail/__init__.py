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
    version = "0.2.7"
    project = "eavekit/eavekit-plugin-mail"
    depends = ("eavekit/eavekit-plugin-safety >=0.1,<0.2",)
    needs = ("vault",)
    provides = ("mail",)
    metadata = store.meta
    sealed = (("mail_queue", "to", "mail.letter"), ("mail_queue", "text", "mail.letter"))
    permissions = (Permission("mail:manage", "看和处理等着发的邮件", "邮件"),)
    settings = (
        Setting("mail_box", "用哪家的邮箱", OWN, "选了一家，服务器和端口就不用填", choices=(OWN, *BOXES), careful=True),
        Setting("mail_host", "邮箱服务器", "", "只在自定义时要填，空着就不发邮件", careful=True),
        Setting("mail_port", "端口", 465, "只在自定义时要填。465 全程加密，别的端口先连上再加密", least=1, most=65535, careful=True),
        Setting("mail_user", "登录邮箱的账号", "", careful=True),
        Setting("mail_password", "密码或授权码", "", "站点要当成秘密保存，不要显示出来", secret=True, careful=True),
        Setting("mail_from", "从哪个地址发", "", "选了一家时可以空着，就用账号。自定义时空着就不发邮件"),
        Setting("mail_name", "发件人的名字", ""),
        Setting("mail_owner", "站长的邮箱", "", "空着就不给站长发", careful=True),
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
        return {"mail stuck": f"有 {stuck} 封邮件一直发不出去，看看邮箱的设置"} if stuck else {}
