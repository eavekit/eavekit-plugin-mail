<img src="docs/banner.svg" width="100%" alt="邮件：替别的插件跑腿送信">

# 邮件

为其他插件提供邮件发送，失败时自动重试。

## 做什么

- 先排队再发，跟着调用一方的事务走：事情没成，信也不会出去。
- 发不出去隔 1 分钟到 10 小时再试，共 5 次。
- 没发出去的在后台看得到，为什么也写着，能马上再试或者撤掉。
- 常见的邮箱选一下就行，只填账号和密码。
- 能给自己试发一封，没成会说原因，密码该去哪里拿也一起告诉你。
- 收件人和正文在库里是加密的，发完就删。

不做的：带样式的信、附件、群发、收信。

## 安装和开关

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Mail()])
```

1. 在 `mail_box` 选用哪家的邮箱，填 `mail_user` 和 `mail_password`，再填 `mail_owner`。没有你那家，就留着“自定义”，自己填 `mail_host`、`mail_port` 和 `mail_from`。没填齐时什么也不做。
2. 填好后在后台试发一封。
3. 站点想让 `host.notify` 也发邮件，就在里面调 `tell_owner`。

页面用现成的：`import mail from 'eavekit-mail-web/page.js'`，把 `mail(host)` 放进 `createKit` 的 `plugins`。装了插件管理的站点，在后台装上就有。

要协议 0.1，SQLite、PostgreSQL、MySQL、MariaDB 都行，不用参数。站点每分钟调一次 `kit.run_tasks(db)`。

不要它：从清单里去掉，重启。

### 能直接选的邮箱

照各家官方说明填的，2026-12-25 查过，都全程加密。

| 选哪家 | 服务器 | 端口 | 密码在哪里拿 | 官方说明 |
|---|---|---|---|---|
| 阿里云企业邮箱 | `smtp.qiye.aliyun.com` | 465 | 网页邮箱：设置、账户与安全、账户安全、三方客户端安全密码 | [看](https://help.aliyun.com/zh/document_detail/36576.html) |
| 阿里云邮件推送 | `smtpdm.aliyun.com` | 465 | 邮件推送控制台：发信地址、设置 SMTP 密码 | [看](https://help.aliyun.com/zh/direct-mail/smtp-endpoints) |
| QQ 邮箱 | `smtp.qq.com` | 465 | 网页邮箱：设置、账号与安全、安全设置，开启服务后生成授权码。不是 QQ 密码 | [看](https://help.mail.qq.com/detail/108/1090) |
| 腾讯企业邮箱 | `smtp.exmail.qq.com` | 465 | 邮箱的密码；开了安全登录的，在网页邮箱的设置里生成客户端专用密码 | [看](https://open.work.weixin.qq.com/help2/pc/19886) |
| 163 邮箱 | `smtp.163.com` | 465 | 网页邮箱：设置、POP3/SMTP/IMAP，开启服务后生成授权码，只显示一次 | [看](https://help.mail.163.com/faqDetail.do?code=d7a5dc8471cd0c0e8b4b8f4f8e49998b374173cfe9171305fa1ce630d7f67ac2a5feb28b66796d3b) |
| Gmail | `smtp.gmail.com` | 465 | 谷歌账号先开两步验证，再到 myaccount.google.com/apppasswords 建一个应用专用密码 | [看](https://support.google.com/accounts/answer/185833) |

- 阿里云企业邮箱的新账号，默认不让程序登录。管理员先在域管理后台的“安全、账号安全、访问策略”里关掉三方客户端访问策略，等 5 分钟。
- 阿里云企业邮箱和邮件推送都有发信次数限制，企业邮箱的具体数字[不对外公布](https://help.aliyun.com/zh/document_detail/36642.html)。被拦下时这一轮先停，过一会儿自己再试。验证码发得多的站，更适合用邮件推送。
- Outlook 个人邮箱选不了：[微软要求](https://support.microsoft.com/en-us/outlook/pop-imap-and-smtp-settings-for-outlook-com)用网页授权登录，光有密码连不上。
- 从哪个地址发，默认就是账号。多数邮箱不许填别的。

密码只留在服务器上，后台、日志和报错里都不出现。填的时候直接改配置文件或在设置页里输，别写进命令，命令会留在历史记录里。

## 依赖

- 要一起装：[安全防护](https://github.com/eavekit/eavekit-plugin-safety) 0.1.x。站点自己给 `vault` 的，在 `site.toml` 里写明替代，不然启动时报错，报错里有写法：

```toml
[replace]
"eavekit/eavekit-plugin-safety" = "site"
```

- 必须有的：能力 `vault`，由站点或别的插件提供。`seal(用途, 文字)` 封起来，`open(用途, 密文)` 打开，打不开抛 `ValueError`。用途是 `mail.letter`。
- 给别人用的：能力 `mail`，写 `kit.service("mail")` 拿到，没装时是 `None`。前三个都不提交：

| 函数 | 作用 |
|---|---|
| `later(db, 键, 收件人, 标题, 正文, minutes=0, stop="")` | 过几分钟发。键相同的只排一封，最长 80 个字符。`stop` 是退订地址 |
| `cancel(db, 键)` | 还没发就撤掉，返回来没来得及 |
| `tell_owner(db, 种类, 标题, 正文)` | 告诉站长，同一类 10 分钟内攒成一封 |
| `now(键)` | 这封不等下一轮，马上发，例如验证码。排好并提交以后，放在后台任务里调。没成就留在队列里照常重试 |

- 往公共位置 `monitor.checks` 放了有几封信一直发不出去，由告警插件来问。
- 会连选的那家或 `mail_host` 指的邮箱服务器，连不上就留在队列里重试。

## 设置

| 键 | 名字 | 默认 | 说明 |
|---|---|---|---|
| `mail_box` | 邮箱服务商 | 自定义 | 选择服务商后，无需填写服务器和端口 |
| `mail_host` | 邮箱服务器 | 空 | 仅“自定义”时需要填写；留空则不发送邮件 |
| `mail_port` | 端口 | 465 | 仅“自定义”时需要填写。465 端口使用 SSL/TLS，其他端口使用 STARTTLS |
| `mail_user` | 邮箱账号 | 空 | |
| `mail_password` | 密码或授权码 | 空 | 加密保存，不会显示 |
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
| `GET /admin/mail` | `mail:manage` | 发信开着没有，还有哪些信等着发、试了几次、上次为什么没成。不给收件人和正文 |
| `GET /admin/mail/boxes` | `mail:manage` | 能直接选的邮箱，和密码在哪里拿 |
| `POST /admin/mail/test` | `mail:manage` | 马上给 `mail_owner` 发一封，没成回 502 和原因 |
| `POST /admin/mail/{lid}/again` | `mail:manage` | 不等了，下一轮就发 |
| `POST /admin/mail/{lid}/drop` | `mail:manage` | 不发了 |

## 数据表

| 表 | 存什么 | 有没有个人信息 |
|---|---|---|
| `mail_queue` | 等着发的邮件，发完就删 | 有，收件人和正文，都加密 |

## 停用和移除

没发出去的信留在 `mail_queue`，重新装上会接着发，可能已经过时，不想发就先清空这张表。不再要了，先备份，再删 `mail_queue` 表。

## 升级记录

### 0.2.8

后台的按钮、提示、报错和设置名换成软件里通行的说法，例如“试一封”改成“测试邮件”。设置的键、存着的值和接口都没有变，不用重新填。

最低要求没有变，没有升级步骤，能直接退回 0.2.7。

### 0.2.7

MySQL、MariaDB 也能用了，给站长的提醒在那上面也排着队攒，不会各发一封。别的没有变。

要框架 0.1.25。没有升级步骤，能直接退回 0.2.6。

### 0.2.6

前端的写法换成 `blocks`，`mailPlugin({ menus })` 改成 `mailPlugin({ blocks })`，页面和地址不变。写明了库里哪几列是加密的，换主密钥前站点能自己核对，不用另外记。带上两张截图，插件管理 0.5.0 起在市场里看得到。页面上的时间按站点设的时区写（`host.zone`），站点没说就按设备的。

要框架 0.1.23，它不再认老写法。没有升级步骤。要退回 0.2.5，框架一起退到 0.1.22。

### 0.2.5

写上了标签，简介换成好懂的一句，插件管理 0.3.2 起看得到。功能没变，没有升级步骤，能直接退回 0.2.4。

### 0.2.4

后台有现成的邮件页，装了插件管理的站点，装上就有。要框架 0.1.10。自己给 `vault` 的站点，升级时在 `site.toml` 加上“依赖”里写的替代。没有升级步骤，能直接退回 0.2.3。

### 0.2.3

多了 `mail_box`，常见的邮箱选一下就行。试发没成时，原因说得更细。多了 `now`，验证码不用等下一轮。邮箱嫌发得太多时，这一轮先停。原来的设置不用动，`mail_box` 默认是自定义，照旧用自己填的。没有升级步骤。退回 0.2.2 前，先把 `mail_host`、`mail_port` 和 `mail_from` 填上，旧版不认 `mail_box`。

### 0.2.2

端口只收 1 到 65535。设置不合范围的当没填。没有升级步骤，能直接退回 0.2.1。

### 0.2.1

后台能按名字找到它来安装。改邮箱服务器、端口、账号、密码和站长的邮箱，要重新验证身份。要框架 0.1.5。没有升级步骤，能直接退回 0.2.0。

### 0.2.0

多了看队列、马上再试、撤掉、试发一封四个接口，和权限 `mail:manage`。同一轮的信共用一个连接，发信排在同一轮别的任务后面，刚排的信不用再等一分钟。`mail_queue` 多一列 `error`，由 `kit.prepare()` 自己加上。没有升级步骤，能直接退回 0.1.0。

### 0.1.0

第一版，没有升级步骤。原来就有 `mail_queue` 表的站点直接接着用，`vault` 的钥匙没换就能读出排着队的信。

## 动手改

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

[怎么测](https://github.com/eavekit/eavekit/blob/main/docs/test-a-plugin.md) · [怎么发版](https://github.com/eavekit/eavekit/blob/main/docs/release.md)

许可证：[Apache-2.0](LICENSE)。
