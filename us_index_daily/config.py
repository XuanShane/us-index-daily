"""配置读取：环境变量优先，其次同目录 .env（本地测试用）。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def load_dotenv(path: Path) -> None:
    """极简 .env 解析，已存在的环境变量不覆盖。"""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass
class MailConfig:
    host: str = ""
    port: int = 465
    user: str = ""
    password: str = ""
    mail_from: str = ""
    mail_to: list[str] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        return bool(self.host and self.user and self.password and self.mail_to)

    def missing(self) -> list[str]:
        miss = []
        if not self.host:
            miss.append("SMTP_HOST")
        if not self.user:
            miss.append("SMTP_USER")
        if not self.password:
            miss.append("SMTP_PASS")
        if not self.mail_to:
            miss.append("MAIL_TO")
        return miss


def load_mail_config(env_file: Path | None = None) -> MailConfig:
    if env_file:
        load_dotenv(env_file)

    user = os.getenv("SMTP_USER", "").strip()
    raw_to = os.getenv("MAIL_TO", "").strip()
    recipients = [x.strip() for x in raw_to.replace(";", ",").split(",") if x.strip()]

    try:
        port = int(os.getenv("SMTP_PORT", "465") or 465)
    except ValueError:
        port = 465

    return MailConfig(
        host=os.getenv("SMTP_HOST", "").strip(),
        port=port,
        user=user,
        password=os.getenv("SMTP_PASS", "").strip(),
        mail_from=os.getenv("MAIL_FROM", "").strip() or user,
        mail_to=recipients,
    )
