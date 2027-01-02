"""常见邮箱的发信地址。选了哪家，服务器和端口就用这里的，只剩账号和密码要填。

每一条都照那家的官方说明填，改了要连日期一起改。Outlook 不收密码了，所以不在里面。"""

from dataclasses import dataclass

from .text import T

CHECKED = "2026-12-25"
OWN = "自定义"  # i18n: 存进设置的值


@dataclass(frozen=True)
class Box:
    host: str
    password: str  # 密码在哪里拿
    page: str  # 官方说明
    refused: str = ""  # 登录不上时，除了密码还该看哪里
    port: int = 465  # 几家都收全程加密的 465
    title: str = ""  # 显示的名字，能换语言。下面 BOXES 的键是存进设置的值，不能改


BOXES = {
    "阿里云企业邮箱": Box(  # i18n: 存进设置的值
        "smtp.qiye.aliyun.com",
        T("box.qiye.password"),
        "https://help.aliyun.com/zh/document_detail/36576.html",
        T("box.qiye.refused"),
        title=T("box.qiye"),
    ),
    "阿里云邮件推送": Box(  # i18n: 存进设置的值
        "smtpdm.aliyun.com",
        T("box.push.password"),
        "https://help.aliyun.com/zh/direct-mail/smtp-endpoints",
        T("box.push.refused"),
        title=T("box.push"),
    ),
    "QQ 邮箱": Box(  # i18n: 存进设置的值
        "smtp.qq.com",
        T("box.qq.password"),
        "https://help.mail.qq.com/detail/108/1090",
        title=T("box.qq"),
    ),
    "腾讯企业邮箱": Box(  # i18n: 存进设置的值
        "smtp.exmail.qq.com",
        T("box.exmail.password"),
        "https://open.work.weixin.qq.com/help2/pc/19886",
        title=T("box.exmail"),
    ),
    "163 邮箱": Box(  # i18n: 存进设置的值
        "smtp.163.com",
        T("box.163.password"),
        "https://help.mail.163.com/faqDetail.do?code=d7a5dc8471cd0c0e8b4b8f4f8e49998b374173cfe9171305fa1ce630d7f67ac2a5feb28b66796d3b",
        title=T("box.163"),
    ),
    "Gmail": Box(
        "smtp.gmail.com",
        T("box.gmail.password"),
        "https://support.google.com/accounts/answer/185833",
        T("box.gmail.refused"),
        title=T("box.gmail"),
    ),
}
