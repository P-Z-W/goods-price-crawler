from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class PriceAlert:
    """降价通知的数据载体"""
    product_id: int
    product_name: str
    url: str
    current_price: float
    target_price: float
    lowest_price: float | None = None


class BaseNotifier(ABC):
    """通知渠道抽象基类，子类只需实现 send()"""

    @abstractmethod
    def send(self, alert: PriceAlert) -> bool:
        """发送通知，成功返回 True，失败返回 False（内部捕获异常，不向外抛出）"""
