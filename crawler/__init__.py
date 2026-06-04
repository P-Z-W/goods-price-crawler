from crawler.base import BaseCrawler, SearchResult
from crawler.sites.amazon import AmazonCrawler
from crawler.sites.jd import JDCrawler
from crawler.sites.taobao import TaobaoCrawler
from utils.logger import logger

# 平台标识 → 爬虫类，新增平台只需在此注册
_REGISTRY: dict[str, type[BaseCrawler]] = {
    "jd": JDCrawler,
    "taobao": TaobaoCrawler,
    "amazon": AmazonCrawler,
}


def get_crawler(platform: str) -> BaseCrawler | None:
    """根据平台标识返回对应爬虫实例，未知平台返回 None"""
    cls = _REGISTRY.get(platform)
    return cls() if cls else None


def search_products(platform: str, keyword: str, limit: int = 10) -> list[SearchResult]:
    """
    关键词搜索指定平台的商品，返回 SearchResult 列表。
    搜索失败或平台不支持时返回空列表（不抛异常）。
    """
    crawler = get_crawler(platform)
    if crawler is None:
        logger.warning(f"search_products: 未知平台 '{platform}'")
        return []
    try:
        return crawler.search(keyword, limit=limit)
    except NotImplementedError:
        logger.warning(f"search_products: {platform} 暂不支持搜索")
        return []
    except Exception as exc:
        logger.error(f"search_products: platform={platform} keyword={keyword!r} 失败: {exc}")
        return []
