import sys
from pathlib import Path

from loguru import logger

# 日志文件存放目录，不存在时自动创建
_LOG_DIR = Path(__file__).parent.parent / "logs"
_LOG_DIR.mkdir(exist_ok=True)

# 移除 loguru 默认的 stderr 处理器
logger.remove()

# 控制台：INFO 及以上，彩色格式
logger.add(
    sys.stdout,
    level="INFO",
    colorize=True,
    format=(
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>"
    ),
)

# 文件：DEBUG 及以上，每天午夜轮转，保留 30 天
logger.add(
    _LOG_DIR / "crawler.log",
    level="DEBUG",
    encoding="utf-8",
    rotation="00:00",
    retention="30 days",
    format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{line} - {message}",
)
