import re

import httpx
from bs4 import BeautifulSoup

from crawler.base import BaseCrawler, CrawlerError, ProductInfo
from middleware.headers import default_headers, json_headers
from middleware.retry import retry
from utils.logger import logger

# 从京东商品 URL 提取 SKU ID，如 /100012043978.html → 100012043978
_SKU_RE = re.compile(r"/(\d{6,}?)\.html")


class JDCrawler(BaseCrawler):
    """
    京东商品爬虫。
    - 价格：调用官方价格接口 p.3.cn，无需渲染 JS，速度快且稳定。
    - 商品名：直接请求商品页 HTML，从初始 HTML 中提取（京东名称不依赖 JS）。
    - 搜索：京东强制登录验证，不支持关键词搜索，请直接粘贴商品链接。
    """

    def crawl(self, url: str) -> ProductInfo:
        sku_id = self._extract_sku(url)
        if not sku_id:
            raise CrawlerError(f"无法从 URL 提取 SKU ID: {url}")

        logger.debug(f"[JD] 开始抓取 sku_id={sku_id}")
        price = self._fetch_price(sku_id)
        name = self._fetch_name(url)

        logger.info(f"[JD] sku={sku_id} 价格={price} 名称={name!r}")
        return ProductInfo(
            price=price,
            name=name,
            currency="CNY",
            is_available=price is not None,
        )

    # ── 内部方法 ──────────────────────────────────────────────────────────

    def _extract_sku(self, url: str) -> str | None:
        m = _SKU_RE.search(url)
        return m.group(1) if m else None

    @retry(max_retries=3, backoff=2.0, exceptions=(httpx.HTTPError, ValueError))
    def _fetch_price(self, sku_id: str) -> float | None:
        """调用京东价格接口，返回当前售价"""
        api_url = f"https://p.3.cn/prices/mgets?skuIds=J_{sku_id}&type=1"
        resp = httpx.get(
            api_url,
            headers=json_headers(referer=f"https://item.jd.com/{sku_id}.html"),
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        if not data or "p" not in data[0]:
            logger.warning(f"[JD] 价格接口返回数据异常: {data}")
            return None
        return float(data[0]["p"])

    @retry(max_retries=2, backoff=1.0, exceptions=(httpx.HTTPError,))
    def _fetch_name(self, url: str) -> str | None:
        """从商品页 HTML 提取商品名称"""
        resp = httpx.get(
            url,
            headers=default_headers(),
            timeout=15,
            follow_redirects=True,
        )
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")

        # 优先取商品详情区的名称元素
        for selector in ("div.sku-name", "div#name h1", ".itemInfo-wrap .sku-name"):
            el = soup.select_one(selector)
            if el:
                return el.get_text(strip=True)

        # 退路：从 <title> 中提取，去掉末尾的"_京东"等后缀
        if soup.title and soup.title.string:
            return soup.title.string.split("_")[0].strip()

        return None
