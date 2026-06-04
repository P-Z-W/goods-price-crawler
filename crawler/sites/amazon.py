import re
import urllib.parse

import httpx
from bs4 import BeautifulSoup

from crawler.base import BaseCrawler, CrawlerError, ProductInfo, SearchResult
from crawler.browser import new_page
from middleware.headers import default_headers
from middleware.retry import retry
from utils.logger import logger

# ASIN 是亚马逊商品唯一标识，10位字母数字
_ASIN_RE = re.compile(r"/dp/([A-Z0-9]{10})")

# 各站点货币映射
_CURRENCY_MAP = {
    "amazon.co.jp": "JPY",
    "amazon.co.uk": "GBP",
    "amazon.de": "EUR",
    "amazon.fr": "EUR",
    "amazon.cn": "CNY",
}


class AmazonCrawler(BaseCrawler):
    """
    亚马逊商品爬虫（Playwright 渲染）。
    价格有时在初始 HTML 中，但为兼容动态定价统一使用浏览器渲染。
    """

    def crawl(self, url: str) -> ProductInfo:
        asin = self._extract_asin(url)
        if not asin:
            raise CrawlerError(f"无法从 URL 提取 ASIN: {url}")

        logger.debug(f"[Amazon] 开始抓取 ASIN={asin}")
        return self._fetch_with_browser(url)

    def _extract_asin(self, url: str) -> str | None:
        m = _ASIN_RE.search(url)
        return m.group(1) if m else None

    def _detect_currency(self, url: str) -> str:
        for domain, currency in _CURRENCY_MAP.items():
            if domain in url:
                return currency
        return "USD"

    @retry(max_retries=2, backoff=3.0)
    def _fetch_with_browser(self, url: str) -> ProductInfo:
        with new_page(headless=True) as page:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            try:
                page.wait_for_selector("#productTitle, .a-price", timeout=10_000)
            except Exception:
                logger.warning("[Amazon] 关键元素未出现，页面可能加载不完整")
            html = page.content()

        return self._parse(html, url)

    def _parse(self, html: str, url: str) -> ProductInfo:
        soup = BeautifulSoup(html, "lxml")

        price: float | None = None
        # .a-offscreen 是亚马逊无障碍隐藏元素，包含完整价格字符串
        for selector in (
            "#priceblock_ourprice",
            "#priceblock_dealprice",
            ".a-price .a-offscreen",
            "#corePrice_feature_div .a-offscreen",
            "#apex_offerDisplay_desktop .a-offscreen",
        ):
            el = soup.select_one(selector)
            if el:
                raw = el.get_text(strip=True)
                # 去除货币符号和千位分隔符，只保留数字和小数点
                cleaned = re.sub(r"[^\d.]", "", raw.split()[0] if raw else "")
                try:
                    price = float(cleaned)
                    break
                except ValueError:
                    continue

        name: str | None = None
        el = soup.select_one("#productTitle")
        if el:
            name = el.get_text(strip=True)

        if price is None:
            logger.warning(f"[Amazon] 未能解析出价格，URL={url}")

        return ProductInfo(
            price=price,
            name=name,
            currency=self._detect_currency(url),
            is_available=price is not None,
        )

    # ── 关键词搜索 ────────────────────────────────────────────────────────

    @retry(max_retries=2, backoff=2.0, exceptions=(httpx.HTTPError,))
    def search(self, keyword: str, limit: int = 10) -> list[SearchResult]:
        """搜索亚马逊商品（httpx + BS4，搜索结果页部分内容在初始 HTML 中）"""
        encoded = urllib.parse.quote(keyword)
        url = f"https://www.amazon.com/s?k={encoded}"

        resp = httpx.get(
            url,
            headers=default_headers(referer="https://www.amazon.com/"),
            timeout=20,
            follow_redirects=True,
        )
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "lxml")
        results: list[SearchResult] = []

        for item in soup.select("[data-component-type='s-search-result']"):
            if len(results) >= limit:
                break

            # 商品名
            name_el = item.select_one("h2 .a-text-normal, h2 span")
            name = name_el.get_text(strip=True) if name_el else None
            if not name:
                continue

            # 商品链接
            a_tag = item.select_one("h2 a")
            href = a_tag.get("href", "") if a_tag else ""
            if not href:
                continue
            if not href.startswith("http"):
                href = "https://www.amazon.com" + href
            # 截取到 /dp/ASIN 部分，去掉多余参数
            asin_match = re.search(r"/dp/([A-Z0-9]{10})", href)
            if asin_match:
                href = f"https://www.amazon.com/dp/{asin_match.group(1)}"

            results.append(SearchResult(name=name, url=href, platform="amazon"))

        logger.info(f"[Amazon] 关键词「{keyword}」搜索到 {len(results)} 条结果")
        return results
