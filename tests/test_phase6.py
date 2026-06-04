"""
阶段6验证测试：淘宝和亚马逊爬虫（mock Playwright，验证解析逻辑）。
运行：python -m pytest tests/test_phase6.py -v
"""

from unittest.mock import MagicMock, patch

import pytest

from crawler import get_crawler
from crawler.base import CrawlerError
from crawler.sites.taobao import TaobaoCrawler
from crawler.sites.amazon import AmazonCrawler


# ── 爬虫工厂测试 ────────────────────────────────────────────────────────────

class TestCrawlerFactory:

    def test_注册平台均可获取到爬虫(self):
        assert get_crawler("jd") is not None
        assert get_crawler("taobao") is not None
        assert get_crawler("amazon") is not None

    def test_未知平台返回None(self):
        assert get_crawler("unknown") is None
        assert get_crawler("") is None


# ── TaobaoCrawler 单元测试 ──────────────────────────────────────────────────

class TestTaobaoCrawler:

    def test_extract_id_标准URL(self):
        c = TaobaoCrawler()
        assert c._extract_id("https://item.taobao.com/item.htm?id=123456789") == "123456789"

    def test_extract_id_天猫URL(self):
        c = TaobaoCrawler()
        assert c._extract_id("https://detail.tmall.com/item.htm?id=987654321&skuId=1") == "987654321"

    def test_extract_id_无效URL返回None(self):
        c = TaobaoCrawler()
        assert c._extract_id("https://www.taobao.com/") is None

    def test_parse_正常价格HTML(self):
        html = """
        <html><body>
          <span class="tb-rmb-num">299.00</span>
          <h1 class="tb-main-title">精品测试商品</h1>
        </body></html>
        """
        c = TaobaoCrawler()
        info = c._parse(html, "https://item.taobao.com/item.htm?id=1")
        assert info.price == 299.0
        assert info.name == "精品测试商品"
        assert info.is_available is True

    def test_parse_价格带千位分隔符(self):
        html = '<html><body><span class="tb-rmb-num">1,299.00</span></body></html>'
        c = TaobaoCrawler()
        info = c._parse(html, "https://item.taobao.com/item.htm?id=1")
        assert info.price == 1299.0

    def test_parse_无价格元素(self):
        html = "<html><body><p>需要登录</p></body></html>"
        c = TaobaoCrawler()
        info = c._parse(html, "https://item.taobao.com/item.htm?id=1")
        assert info.price is None
        assert info.is_available is False

    def test_crawl_无效URL抛出CrawlerError(self):
        c = TaobaoCrawler()
        with pytest.raises(CrawlerError):
            c.crawl("https://www.taobao.com/")

    def test_crawl_完整流程_mock浏览器(self):
        html = '<html><body><span class="tb-rmb-num">888.00</span><h1 class="tb-main-title">淘宝商品</h1></body></html>'
        mock_page = MagicMock()
        mock_page.content.return_value = html
        mock_page.goto = MagicMock()
        mock_page.wait_for_selector = MagicMock()

        mock_ctx = MagicMock()
        mock_ctx.__enter__ = MagicMock(return_value=mock_page)
        mock_ctx.__exit__ = MagicMock(return_value=False)

        with patch("crawler.sites.taobao.new_page", return_value=mock_ctx):
            c = TaobaoCrawler()
            info = c.crawl("https://item.taobao.com/item.htm?id=123456")

        assert info.price == 888.0
        assert info.name == "淘宝商品"


# ── AmazonCrawler 单元测试 ──────────────────────────────────────────────────

class TestAmazonCrawler:

    def test_extract_asin_标准URL(self):
        c = AmazonCrawler()
        assert c._extract_asin("https://www.amazon.com/dp/B09G9FPHY6") == "B09G9FPHY6"

    def test_extract_asin_含商品名URL(self):
        c = AmazonCrawler()
        asin = c._extract_asin("https://www.amazon.com/Some-Product-Name/dp/B08N5WRWNW/ref=sr")
        assert asin == "B08N5WRWNW"

    def test_extract_asin_无效URL返回None(self):
        c = AmazonCrawler()
        assert c._extract_asin("https://www.amazon.com/s?k=laptop") is None

    def test_detect_currency_各站点(self):
        c = AmazonCrawler()
        assert c._detect_currency("https://www.amazon.com/dp/B09") == "USD"
        assert c._detect_currency("https://www.amazon.co.jp/dp/B09") == "JPY"
        assert c._detect_currency("https://www.amazon.co.uk/dp/B09") == "GBP"
        assert c._detect_currency("https://www.amazon.de/dp/B09") == "EUR"

    def test_parse_现代布局价格(self):
        html = """
        <html><body>
          <span id="productTitle">高端测试商品</span>
          <span class="a-price"><span class="a-offscreen">$299.99</span></span>
        </body></html>
        """
        c = AmazonCrawler()
        info = c._parse(html, "https://www.amazon.com/dp/B09G9FPHY6")
        assert info.price == 299.99
        assert info.name == "高端测试商品"
        assert info.currency == "USD"

    def test_parse_旧布局价格(self):
        html = """
        <html><body>
          <span id="priceblock_ourprice">$149.99</span>
        </body></html>
        """
        c = AmazonCrawler()
        info = c._parse(html, "https://www.amazon.com/dp/B09G9FPHY6")
        assert info.price == 149.99

    def test_parse_无价格时is_available为False(self):
        html = "<html><body><p>Currently unavailable</p></body></html>"
        c = AmazonCrawler()
        info = c._parse(html, "https://www.amazon.com/dp/B09G9FPHY6")
        assert info.price is None
        assert info.is_available is False

    def test_crawl_无效URL抛出CrawlerError(self):
        c = AmazonCrawler()
        with pytest.raises(CrawlerError):
            c.crawl("https://www.amazon.com/s?k=laptop")
