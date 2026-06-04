from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ProductInfo:
    """爬虫返回的商品快照，price=None 表示抓取失败或解析不到价格"""
    price: float | None = None
    name: str | None = None
    currency: str = "CNY"
    is_available: bool = True


@dataclass
class SearchResult:
    """搜索结果条目，用于关键词搜索后展示给用户选择"""
    name: str
    url: str
    platform: str
    # 搜索列表页上的参考价，可能为空（加入监控后再精确抓取）
    price: float | None = None


class CrawlerError(Exception):
    """爬虫抓取或解析失败时抛出"""


class BaseCrawler(ABC):
    """所有平台爬虫的抽象基类"""

    @abstractmethod
    def crawl(self, url: str) -> ProductInfo:
        """抓取指定商品 URL，返回 ProductInfo，失败时抛出 CrawlerError"""

    def search(self, keyword: str, limit: int = 10) -> list[SearchResult]:
        """关键词搜索，返回商品列表供用户选择。子类按需覆盖，默认不支持。"""
        raise NotImplementedError(f"{self.__class__.__name__} 暂不支持关键词搜索")
