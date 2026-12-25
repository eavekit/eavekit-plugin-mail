"""常见邮箱的发信地址。选了哪家，服务器和端口就用这里的，只剩账号和密码要填。

每一条都照那家的官方说明填，改了要连日期一起改。Outlook 不收密码了，所以不在里面。"""

from dataclasses import dataclass

CHECKED = "2026-12-25"
OWN = "自定义"


@dataclass(frozen=True)
class Box:
    host: str
    password: str  # 密码在哪里拿
    page: str  # 官方说明
    refused: str = ""  # 登录不上时，除了密码还该看哪里
    port: int = 465  # 几家都收全程加密的 465


BOXES = {
    "阿里云企业邮箱": Box(
        "smtp.qiye.aliyun.com",
        "网页邮箱：设置、账户与安全、账户安全、三方客户端安全密码",
        "https://help.aliyun.com/zh/document_detail/36576.html",
        "新账号默认不让程序登录，管理员要先在域管理后台的“安全、账号安全、访问策略”里关掉三方客户端访问策略，等 5 分钟",
    ),
    "阿里云邮件推送": Box(
        "smtpdm.aliyun.com",
        "邮件推送控制台：发信地址、设置 SMTP 密码",
        "https://help.aliyun.com/zh/direct-mail/smtp-endpoints",
        "这个地址只管杭州区，别的区选自定义；刚建的发信地址要等 10 分钟",
    ),
    "QQ 邮箱": Box(
        "smtp.qq.com",
        "网页邮箱：设置、账号与安全、安全设置，开启服务后生成授权码。不是 QQ 密码",
        "https://help.mail.qq.com/detail/108/1090",
    ),
    "腾讯企业邮箱": Box(
        "smtp.exmail.qq.com",
        "邮箱的密码；开了安全登录的，在网页邮箱的设置里生成客户端专用密码",
        "https://open.work.weixin.qq.com/help2/pc/19886",
    ),
    "163 邮箱": Box(
        "smtp.163.com",
        "网页邮箱：设置、POP3/SMTP/IMAP，开启服务后生成授权码，只显示一次",
        "https://help.mail.163.com/faqDetail.do?code=d7a5dc8471cd0c0e8b4b8f4f8e49998b374173cfe9171305fa1ce630d7f67ac2a5feb28b66796d3b",
    ),
    "Gmail": Box(
        "smtp.gmail.com",
        "谷歌账号先开两步验证，再到 myaccount.google.com/apppasswords 建一个应用专用密码",
        "https://support.google.com/accounts/answer/185833",
        "单位和学校的账号、开了高级保护的账号没有应用专用密码",
    ),
}
