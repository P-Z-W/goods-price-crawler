import re
import urllib.parse

from bs4 import BeautifulSoup

from crawler.base import BaseCrawler, CrawlerError, ProductInfo, SearchResult
from crawler.browser import new_page
from middleware.retry import retry
from utils.logger import logger

# 从淘宝/天猫 URL 提取商品 ID
_ITEM_ID_RE = re.compile(r"[?&]id=(\d+)")


class TaobaoCrawler(BaseCrawler):
    """
    淘宝/天猫商品爬虫。
    价格由 JS 动态渲染，必须使用 Playwright 真实浏览器抓取。
    注：部分商品需要登录才能看到价格，此时 price 返回 None。
    """

    def crawl(self, url: str) -> ProductInfo:
        item_id = self._extract_id(url)
        if not item_id:
            raise CrawlerError(f"无法从 URL 提取商品 ID: {url}")

        logger.debug(f"[Taobao] 开始抓取 item_id={item_id}")
        return self._fetch_with_browser(url)

    def _extract_id(self, url: str) -> str | None:
        m = _ITEM_ID_RE.search(url)
        return m.group(1) if m else None

    @retry(max_retries=2, backoff=3.0)
    def _fetch_with_browser(self, url: str) -> ProductInfo:
        with new_page(headless=True) as page:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            try:
                page.wait_for_selector(
                    ".tb-rmb-num, #J_StrPrice .tb-rmb-num, .priceInfo .price",
                    timeout=10_000,
                )
            except Exception:
                logger.warning("[Taobao] 价格元素未出现，可能需要登录或页面结构已变更")
            html = page.content()

        return self._parse(html, url)

    def _parse(self, html: str, url: str) -> ProductInfo:
        soup = BeautifulSoup(html, "lxml")

        price: float | None = None
        for selector in (
            ".tb-rmb-num",
            "#J_StrPrice .tb-rmb-num",
            ".priceInfo .price",
            ".itemInfo-wrap .tb-rmb-num",
        ):
            el = soup.select_one(selector)
            if el:
                raw = el.get_text(strip=True).replace(",", "")
                try:
                    price = float(raw)
                    break
                except ValueError:
                    continue

        name: str | None = None
        for selector in ("h1.tb-main-title", ".itemInfo-wrap h1", "h1"):
            el = soup.select_one(selector)
            if el:
                name = el.get_text(strip=True)
                break

        if price is None:
            logger.warning(f"[Taobao] 未能解析出价格，URL={url}")

        return ProductInfo(price=price, name=name, is_available=price is not None)

    # ── 关键词搜索 ────────────────────────────────────────────────────────

    def search(self, keyword: str, limit: int = 10) -> list[SearchResult]:
        """
        搜索淘宝商品（Playwright 渲染）。
        淘宝搜索有登录墙和反爬，结果数量可能少于 limit，属正常现象。
        """
        encoded = urllib.parse.quote(keyword)
        url = f"https://s.taobao.com/search?q={encoded}"

        try:
            return self._search_with_browser(url, keyword, limit)
        except Exception as exc:
            logger.error(f"[Taobao] 搜索失败: {exc}")
            return []

    @retry(max_retries=1, backoff=3.0)
    def _search_with_browser(self, url: str, keyword: str, limit: int) -> list[SearchResult]:
        with new_page(headless=True) as page:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            # 等待商品卡片出现，淘宝 HTML 结构经常变化，多选择器兜底
            try:
                page.wait_for_selector(
                    ".items .item, [class*='Card--'], [class*='item--']",
                    timeout=12_000,
                )
            except Exception:
                logger.warning("[Taobao] 搜索结果元素未出现，可能触发登录墙")
            html = page.content()

        return self._parse_search(html, keyword, limit)

    def _parse_search(self, html: str, keyword: str, limit: int) -> list[SearchResult]:
        soup = BeautifulSoup(html, "lxml")
        results: list[SearchResult] = []

        # 淘宝搜索 HTML 结构按优先级尝试多套选择器
        item_selectors = [
            ".items .item",
            "[class*='Card--']",
            "[class*='item--']",
        ]
        items = []
        for sel in item_selectors:
            items = soup.select(sel)
            if items:
                break

        for item in items:
            if len(results) >= limit:
                break

            # 商品链接（淘宝链接可能含 //，需要补全协议）
            a_tag = item.select_one(
                "a[href*='item.taobao.com'], a[href*='detail.tmall.com'], a[href*='taobao.com']"
            )
            if not a_tag:
                a_tag = item.find("a", href=True)
            if not a_tag:
                continue

            href = a_tag.get("href", "")
            if href.startswith("//"):
                href = "https:" + href
            if not href.startswith("http"):
                continue

            # 商品名称
            name_el = item.select_one(
                "[class*='title'], [class*='Title'], .title-text, .item-title"
            )
            name = name_el.get_text(strip=True) if name_el else a_tag.get_text(strip=True)
            name = name[:80]
            if not name:
                continue

            results.append(SearchResult(name=name, url=href, platform="taobao"))

        logger.info(f"[Taobao] 关键词「{keyword}」搜索到 {len(results)} 条结果")
        return results
