<img src="docs/banner.svg" width="100%" alt="邮件：替别的插件跑腿送信">

# 邮件

简体中文 | [English](README.en.md)

[![版本](https://img.shields.io/github/v/release/eavekit/eavekit-plugin-mail?label=%E7%89%88%E6%9C%AC)](https://github.com/eavekit/eavekit-plugin-mail/releases/latest)
[![测试](https://img.shields.io/github/actions/workflow/status/eavekit/eavekit-plugin-mail/check.yml?event=pull_request&label=%E6%B5%8B%E8%AF%95)](https://github.com/eavekit/eavekit-plugin-mail/actions/workflows/check.yml)
[![框架](https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-mail%2Fmain%2Fpyproject.toml&search=eavekit%3E%3D%28%5B0-9.%5D%2B%29&replace=%E2%89%A5%20$1&label=%E6%A1%86%E6%9E%B6&color=blue)](https://github.com/eavekit/eavekit/releases)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-mail%2Fmain%2Fpyproject.toml&label=Python)](https://www.python.org/downloads/)
[![许可证](https://img.shields.io/github/license/eavekit/eavekit-plugin-mail?label=%E8%AE%B8%E5%8F%AF%E8%AF%81)](LICENSE)

为其他插件提供邮件发送，失败时自动重试。

## 做什么

- 邮件先进入队列，与调用方在同一个事务中提交，业务失败时邮件也不会发出。
- 发送失败时，间隔 1 分钟到 10 小时重试，共 5 次。
- 在后台查看未发出的邮件和失败原因，可以立即重试或取消。
- 常用邮箱只需选择服务商，填写账号和密码。
- 支持发送测试邮件，失败时显示原因和获取密码的位置。
- 收件人和正文在数据库中加密，发送后删除。
- 界面支持简体中文和英文。

不支持：带样式的邮件、附件、群发、收信。

## 安装和开关

需要协议 0.1、框架 0.1.33，支持 SQLite、PostgreSQL、MySQL 和 MariaDB，创建插件时无需参数。站点每分钟调用一次 `kit.run_tasks(db)`。

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Mail()])
```

1. 在 `mail_box` 中选择邮箱服务商，填写 `mail_user`、`mail_password` 和 `mail_owner`。列表中没有的，保留“自定义”，自行填写 `mail_host`、`mail_port` 和 `mail_from`。未填写完整时不发送邮件。
2. 填写后在后台发送测试邮件。
3. 需要让 `host.notify` 也发送邮件时，在其中调用 `tell_owner`。

安装了插件管理的站点，在后台安装后即可使用。自行接入页面时：

```js
import mail from 'eavekit-mail-web/page.js'
```

将 `mail(host)` 放进 `createKit` 的 `plugins`。

停用：从清单中移除插件，然后重启。

### 可直接选择的邮箱

按各服务商的官方说明填写，2026-12-25 核对，全程加密。

| 服务商 | 服务器 | 端口 | 获取密码的位置 | 官方说明 |
|---|---|---|---|---|
| 阿里云企业邮箱 | `smtp.qiye.aliyun.com` | 465 | 网页邮箱：设置、账户与安全、账户安全、三方客户端安全密码 | [查看](https://help.aliyun.com/zh/document_detail/36576.html) |
| 阿里云邮件推送 | `smtpdm.aliyun.com` | 465 | 邮件推送控制台：发信地址、设置 SMTP 密码 | [查看](https://help.aliyun.com/zh/direct-mail/smtp-endpoints) |
| QQ 邮箱 | `smtp.qq.com` | 465 | 网页邮箱：设置、账号与安全、安全设置，开启服务后生成授权码。不是 QQ 密码 | [查看](https://help.mail.qq.com/detail/108/1090) |
| 腾讯企业邮箱 | `smtp.exmail.qq.com` | 465 | 邮箱的密码；启用了安全登录的，在网页邮箱的设置中生成客户端专用密码 | [查看](https://open.work.weixin.qq.com/help2/pc/19886) |
| 163 邮箱 | `smtp.163.com` | 465 | 网页邮箱：设置、POP3/SMTP/IMAP，开启服务后生成授权码，只显示一次 | [查看](https://help.mail.163.com/faqDetail.do?code=d7a5dc8471cd0c0e8b4b8f4f8e49998b374173cfe9171305fa1ce630d7f67ac2a5feb28b66796d3b) |
| Gmail | `smtp.gmail.com` | 465 | 谷歌账号先启用两步验证，再到 myaccount.google.com/apppasswords 创建应用专用密码 | [查看](https://support.google.com/accounts/answer/185833) |

- 阿里云企业邮箱的新账号默认不允许程序登录。管理员需要先在域管理后台的“安全、账号安全、访问策略”中停用三方客户端访问策略，等待 5 分钟后生效。
- 阿里云企业邮箱和邮件推送都有发信次数限制，企业邮箱的具体数字[不对外公布](https://help.aliyun.com/zh/document_detail/36642.html)。达到限制时本轮暂停，稍后自动重试。验证码发送较多的站点，更适合使用邮件推送。
- 不支持 Outlook 个人邮箱：[微软要求](https://support.microsoft.com/en-us/outlook/pop-imap-and-smtp-settings-for-outlook-com)使用网页授权登录，仅凭密码无法连接。
- 发件地址默认为邮箱账号，多数邮箱不允许使用其他地址。

密码只保存在服务器上，不会出现在后台、日志和报错中。请直接修改配置文件或在设置页面中填写，不要写进命令，命令会留在历史记录中。

## 依赖

- 要一起装：[安全防护](https://github.com/eavekit/eavekit-plugin-safety) 0.1.x。站点自行提供 `vault` 时，在 `site.toml` 中写明替代，否则启动时报错，报错中有写法：

```toml
[replace]
"eavekit/eavekit-plugin-safety" = "site"
```

- 必需：能力 `vault`，由站点或其他插件提供。`seal(用途, 文字)` 加密，`open(用途, 密文)` 解密，无法解密时抛出 `ValueError`。用途为 `mail.letter`。
- 提供给其他插件：能力 `mail`，通过 `kit.service("mail")` 获取，未安装时为 `None`。前三个函数都不提交事务：

| 函数 | 作用 |
|---|---|
| `later(db, 键, 收件人, 标题, 正文, minutes=0, stop="", lang="")` | 延迟几分钟发送。键相同的只保留一封，最长 80 个字符。`stop` 为退订地址。`lang` 为收件人的语言，用于框架 `i18n` 提供的文字，不提供时使用站点的第一种语言 |
| `cancel(db, 键)` | 取消尚未发送的邮件，返回是否取消成功 |
| `tell_owner(db, 种类, 标题, 正文, lang="")` | 通知站长，同一类通知 10 分钟内合并为一封。`lang` 为收件人的语言，合并后的“另外还有 N 条”使用它，不提供时使用站点的第一种语言 |
| `now(键)` | 立即发送，不等待下一轮，例如验证码。加入队列并提交后，在后台任务中调用。失败时留在队列中照常重试 |

- 提供给其他插件：邮件持续发送失败时，在 `monitor.checks` 中报告数量，由告警插件读取。
- 外部连接：连接所选服务商或 `mail_host` 指定的邮箱服务器，无法连接时留在队列中重试。

## 设置

| 键 | 名称 | 默认 | 说明 |
|---|---|---|---|
| `mail_box` | 邮箱服务商 | 自定义 | 选择服务商后，无需填写服务器和端口 |
| `mail_host` | 邮箱服务器 | 空 | 仅“自定义”时需要填写；留空则不发送邮件 |
| `mail_port` | 端口 | 465 | 仅“自定义”时需要填写。465 端口使用 SSL/TLS，其他端口使用 STARTTLS |
| `mail_user` | 邮箱账号 | 空 | |
| `mail_password` | 密码或授权码 | 空 | 加密保存 |
| `mail_from` | 发件地址 | 空 | 选择服务商时可留空，默认使用邮箱账号；“自定义”时留空则不发送邮件 |
| `mail_name` | 发件人名称 | 空 | |
| `mail_owner` | 站长的邮箱 | 空 | 留空则不向站长发送 |

## 权限

| 键 | 能做什么 | 建议给谁 |
|---|---|---|
| `mail:manage` | 管理发件队列 | 站长 |

## 接口

| 接口 | 谁能调 | 做什么 |
|---|---|---|
| `GET /admin/mail` | `mail:manage` | 返回是否启用发送、等待发送的邮件、已尝试次数和上次失败原因，不返回收件人和正文 |
| `GET /admin/mail/boxes` | `mail:manage` | 返回可直接选择的邮箱和获取密码的位置 |
| `POST /admin/mail/test` | `mail:manage` | 立即向 `mail_owner` 发送测试邮件，失败时返回 502 和原因 |
| `POST /admin/mail/{lid}/again` | `mail:manage` | 不再等待，下一轮立即发送 |
| `POST /admin/mail/{lid}/drop` | `mail:manage` | 取消发送 |

## 数据表

| 表 | 存什么 | 有没有个人信息 |
|---|---|---|
| `mail_queue` | 等待发送的邮件，发送后删除 | 有，收件人和正文，均已加密 |

## 停用和移除

停用后，未发出的邮件留在 `mail_queue` 中，重新安装后继续发送，内容可能已过时。不需要发送时，先清空这张表。不再使用时，先备份，再删除 `mail_queue` 表。

## 升级记录

### 0.2.11

各版本的更新内容、升级方法和能否回退，见 [CHANGELOG.md](CHANGELOG.md)。

## 开发

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

[测试方法](https://github.com/eavekit/eavekit/blob/main/docs/test-a-plugin.md) · [发版方法](https://github.com/eavekit/eavekit/blob/main/docs/release.md)

## 许可证

[Apache-2.0](LICENSE)
