from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel


class DatabaseConfig(BaseModel):
    path: str = "data/prices.db"


class SchedulerConfig(BaseModel):
    interval_minutes: int = 60
    run_on_startup: bool = True


class EmailConfig(BaseModel):
    enabled: bool = False
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    sender: str = ""
    recipients: list[str] = []


class WebhookConfig(BaseModel):
    enabled: bool = False
    # 支持 dingtalk / wecom / telegram
    type: str = "dingtalk"
    url: str = ""


class NotifierConfig(BaseModel):
    email: EmailConfig = EmailConfig()
    webhook: WebhookConfig = WebhookConfig()


class CrawlerConfig(BaseModel):
    timeout: int = 30
    max_retries: int = 3
    retry_backoff: float = 2.0
    use_proxy: bool = False


class LoggingConfig(BaseModel):
    level: str = "INFO"


class Settings(BaseModel):
    database: DatabaseConfig = DatabaseConfig()
    scheduler: SchedulerConfig = SchedulerConfig()
    notifier: NotifierConfig = NotifierConfig()
    crawler: CrawlerConfig = CrawlerConfig()
    logging: LoggingConfig = LoggingConfig()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """读取 config/settings.yaml，返回全局配置单例（首次调用后缓存）"""
    config_path = Path(__file__).parent / "settings.yaml"
    with open(config_path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return Settings(**data)
