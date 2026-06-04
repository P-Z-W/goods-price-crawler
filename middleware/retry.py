import functools
import time
from typing import Callable, Type

from utils.logger import logger


def retry(
    max_retries: int = 3,
    backoff: float = 2.0,
    exceptions: tuple[Type[Exception], ...] = (Exception,),
) -> Callable:
    """
    指数退避重试装饰器。
    每次失败等待 backoff * 2^attempt 秒，超过 max_retries 次后抛出最后一个异常。
    """
    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_exc: Exception | None = None
            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except exceptions as exc:
                    last_exc = exc
                    if attempt == max_retries:
                        break
                    wait = backoff * (2 ** attempt)
                    logger.warning(
                        f"[retry] {func.__name__} 第 {attempt + 1} 次失败: {exc}，"
                        f"{wait:.1f}s 后重试..."
                    )
                    time.sleep(wait)
            raise last_exc  # type: ignore[misc]
        return wrapper
    return decorator
