"""SMTP 发信。"""

from __future__ import annotations

import smtplib
import ssl
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, formatdate, make_msgid

from .config import MailConfig


class MailError(RuntimeError):
    pass


def send(cfg: MailConfig, subject: str, text: str, html: str) -> None:
    if not cfg.ready:
        raise MailError("邮件配置不完整，缺少：" + ", ".join(cfg.missing()))

    msg = MIMEMultipart("alternative")
    msg["Subject"] = Header(subject, "utf-8")
    msg["From"] = formataddr(("美股收盘", cfg.mail_from))
    msg["To"] = ", ".join(cfg.mail_to)
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="us-index-daily")

    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))

    context = ssl.create_default_context()
    try:
        if cfg.port == 465:
            server = smtplib.SMTP_SSL(cfg.host, cfg.port, timeout=30, context=context)
        else:
            server = smtplib.SMTP(cfg.host, cfg.port, timeout=30)
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()

        with server:
            server.login(cfg.user, cfg.password)
            server.sendmail(cfg.mail_from, cfg.mail_to, msg.as_string())
    except smtplib.SMTPAuthenticationError as exc:
        raise MailError(
            f"SMTP 认证失败（多数情况是用了登录密码而非授权码）：{exc}"
        ) from exc
    except smtplib.SMTPException as exc:
        raise MailError(f"SMTP 发送失败：{exc}") from exc
    except OSError as exc:
        raise MailError(f"无法连接 SMTP 服务器 {cfg.host}:{cfg.port} —— {exc}") from exc
