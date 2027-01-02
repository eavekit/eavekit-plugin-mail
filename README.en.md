<img src="docs/banner.svg" width="100%" alt="Mail: runs letters for your other plugins">

# Mail

[简体中文](README.md) | English

[![Version](https://img.shields.io/github/v/release/eavekit/eavekit-plugin-mail?label=Version)](https://github.com/eavekit/eavekit-plugin-mail/releases/latest)
[![Tests](https://img.shields.io/github/actions/workflow/status/eavekit/eavekit-plugin-mail/check.yml?event=pull_request&label=Tests)](https://github.com/eavekit/eavekit-plugin-mail/actions/workflows/check.yml)
[![Framework](https://img.shields.io/badge/dynamic/regex?url=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-mail%2Fmain%2Fpyproject.toml&search=eavekit%3E%3D%28%5B0-9.%5D%2B%29&replace=%E2%89%A5%20$1&label=Framework&color=blue)](https://github.com/eavekit/eavekit/releases)
[![Python](https://img.shields.io/python/required-version-toml?tomlFilePath=https%3A%2F%2Fraw.githubusercontent.com%2Feavekit%2Feavekit-plugin-mail%2Fmain%2Fpyproject.toml&label=Python)](https://www.python.org/downloads/)
[![License](https://img.shields.io/github/license/eavekit/eavekit-plugin-mail?label=License)](LICENSE)

Sends email for other plugins, and retries automatically when it fails.

## What it does

- Email goes into a queue first, in the same transaction as the caller. If the caller's work fails, the email isn't sent either.
- Failed email is retried 5 times, 1 minute to 10 hours apart.
- See unsent email and why it failed in the admin panel, and retry or cancel it there.
- For common providers, just choose yours and enter your account and password.
- You can send a test email. If it fails, you see why, and where to get the password.
- Recipients and text are encrypted in the database and deleted once sent.
- Available in Simplified Chinese and English.

It doesn't support styled email, attachments, mass mailing or receiving email.

## Install and turn on

Requires protocol 0.1 and framework 0.1.33. Supports SQLite, PostgreSQL, MySQL and MariaDB. Creating the plugin takes no arguments. Have your site call `kit.run_tasks(db)` every minute.

```bash
pip install vendor/*.whl
```

```python
kit = Kit(Site(), [Mail()])
```

1. Choose your provider in `mail_box`, and fill in `mail_user`, `mail_password` and `mail_owner`. If yours isn't listed, leave it at “Custom” and fill in `mail_host`, `mail_port` and `mail_from` yourself. No email is sent until everything is filled in.
2. Then send a test email from the admin panel.
3. If `host.notify` should send email too, call `tell_owner` in it.

On a site with Plugin Manager, install it from the admin panel and it's ready to use. To add the page yourself:

```js
import mail from 'eavekit-mail-web/page.js'
```

Put `mail(host)` in the `plugins` of `createKit`.

To stop using it, remove the plugin from the list and restart.

### Providers you can choose

Based on each provider's official instructions, checked on 2026-12-25. Connections are encrypted throughout.

| Provider | Server | Port | Where to get the password | Official guide |
|---|---|---|---|---|
| Alibaba Mail | `smtp.qiye.aliyun.com` | 465 | In webmail: Settings, Account & Security, Account Security, third-party client security password | [View](https://help.aliyun.com/zh/document_detail/36576.html) |
| Alibaba Cloud DirectMail | `smtpdm.aliyun.com` | 465 | In the DirectMail console: Sender Addresses, set the SMTP password | [View](https://help.aliyun.com/zh/direct-mail/smtp-endpoints) |
| QQ Mail | `smtp.qq.com` | 465 | In webmail: Settings, Account & Security, Security Settings. Turn on the service to get an authorization code. This isn't your QQ password | [View](https://help.mail.qq.com/detail/108/1090) |
| Tencent Exmail | `smtp.exmail.qq.com` | 465 | Your mailbox password. If secure login is on, create a client password in the webmail settings | [View](https://open.work.weixin.qq.com/help2/pc/19886) |
| 163 Mail | `smtp.163.com` | 465 | In webmail: Settings, POP3/SMTP/IMAP. Turn on the service to get an authorization code. It's shown only once | [View](https://help.mail.163.com/faqDetail.do?code=d7a5dc8471cd0c0e8b4b8f4f8e49998b374173cfe9171305fa1ce630d7f67ac2a5feb28b66796d3b) |
| Gmail | `smtp.gmail.com` | 465 | Turn on 2-Step Verification in your Google Account, then create an app password at myaccount.google.com/apppasswords | [View](https://support.google.com/accounts/answer/185833) |

- New Alibaba Mail accounts don't let programs sign in by default. An administrator first has to turn off the access policy for third-party clients in the domain admin console, under Security, Account Security, Access Policy. It takes effect after 5 minutes.
- Alibaba Mail and DirectMail both limit how much you can send. Alibaba Mail's exact numbers [aren't published](https://help.aliyun.com/zh/document_detail/36642.html). When the limit is reached, this round stops and is retried later. If your site sends a lot of verification codes, DirectMail suits you better.
- Personal Outlook accounts aren't supported: [Microsoft requires](https://support.microsoft.com/en-us/outlook/pop-imap-and-smtp-settings-for-outlook-com) signing in through a web page, and a password alone can't connect.
- The From address is your email account by default. Most providers don't allow any other address.

The password is stored only on the server and never appears in the admin panel, logs or errors. Edit the configuration file directly or enter it on the settings page. Don't put it in a command, because commands stay in the history.

## Dependencies

- Install together with: [Safeguards](https://github.com/eavekit/eavekit-plugin-safety) 0.1.x. If your site provides `vault` itself, say so in `site.toml`. Otherwise startup fails with an error that shows how to write it:

```toml
[replace]
"eavekit/eavekit-plugin-safety" = "site"
```

- Required: the `vault` capability, from the site or another plugin. `seal(purpose, text)` encrypts, and `open(purpose, sealed)` decrypts and raises `ValueError` if it can't. The purpose is `mail.letter`.
- For other plugins: the `mail` capability, from `kit.service("mail")`, which is `None` if it isn't installed. The first three functions don't commit the transaction:

| Function | What it's for |
|---|---|
| `later(db, key, to, subject, body, minutes=0, stop="", lang="")` | Sends after a few minutes. Only one email is kept for each key, which has up to 80 characters. `stop` is the unsubscribe address. `lang` is the recipient's language, used for text made with the framework's `i18n`. Without it, the site's first language is used |
| `cancel(db, key)` | Cancels an email that hasn't been sent, and returns whether that worked |
| `tell_owner(db, kind, subject, body, lang="")` | Notifies the owner. Notifications of the same kind within 10 minutes are merged into one email. `lang` is the recipient's language, also used for the line that says how many more there are. Without it, the site's first language is used |
| `now(key)` | Sends right away instead of waiting for the next round, for example a verification code. Queue it and commit first, then call this in a background task. If it fails, it stays in the queue and is retried as usual |

- For other plugins: when email keeps failing, the number is reported in `monitor.checks`, which the Alerts plugin reads.
- Outside connections: connects to your provider or to the server in `mail_host`. If it can't be reached, email stays in the queue and is retried.

## Settings

| Key | Name | Default | Description |
|---|---|---|---|
| `mail_box` | Email provider | Custom | Choose a provider and you don't need to enter the server and port |
| `mail_host` | Mail server | Empty | Only needed for a custom provider. Leave empty to turn off email |
| `mail_port` | Port | 465 | Only needed for a custom provider. Port 465 uses SSL/TLS, and other ports use STARTTLS |
| `mail_user` | Email account | Empty | |
| `mail_password` | Password or authorization code | Empty | Stored encrypted |
| `mail_from` | From address | Empty | Optional when you choose a provider: your email account is used. For a custom provider, leaving this empty turns off email |
| `mail_name` | Sender name | Empty | |
| `mail_owner` | Owner's email | Empty | Leave empty to send nothing to the owner |

## Permissions

| Key | What it allows | Suggested for |
|---|---|---|
| `mail:manage` | Manage the outgoing queue | The owner |

## API

| Route | Who can call it | What it does |
|---|---|---|
| `GET /admin/mail` | `mail:manage` | Returns whether sending is on, the email waiting, how many times each was tried and why it last failed. Doesn't return recipients or text |
| `GET /admin/mail/boxes` | `mail:manage` | Returns the providers you can choose and where to get the password |
| `POST /admin/mail/test` | `mail:manage` | Sends a test email to `mail_owner` right away. Returns 502 with the reason if it fails |
| `POST /admin/mail/{lid}/again` | `mail:manage` | Stops waiting and sends it in the next round |
| `POST /admin/mail/{lid}/drop` | `mail:manage` | Cancels it |

## Tables

| Table | What it stores | Personal data |
|---|---|---|
| `mail_queue` | Email waiting to be sent, deleted once sent | Yes, recipients and text, both encrypted |

## Disable and remove

After you disable the plugin, unsent email stays in `mail_queue` and is sent when you install it again, when it may be out of date. If you don't want that, empty this table first. If you no longer need it, back up first, then drop the `mail_queue` table.

## Upgrade notes

For what changed in each version, how to upgrade and whether you can roll back, see [CHANGELOG.md](CHANGELOG.md) (Chinese).

## Development

```bash
pip install vendor/*.whl
pip install --find-links vendor -e '.[dev]'
pytest && (cd web && node --test)
```

[Testing](https://github.com/eavekit/eavekit/blob/main/docs/en/test-a-plugin.md) · [Releasing](https://github.com/eavekit/eavekit/blob/main/docs/release.md) (Chinese)

## License

[Apache-2.0](LICENSE)
