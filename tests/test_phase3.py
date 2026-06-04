"""
阶段3验证测试：mock 网络请求，验证爬虫解析 + DB 写入完整链路。
运行：python -m pytest tests/test_phase3.py -v
"""

from unittest.mock import MagicMock, patch

import pytest

from storage.database import init_db, get_session
from storage.repository import PriceRepository, ProductRepository
from crawler.sites.jd import JDCrawler
from crawler.base import CrawlerError


@pytest.fixture(autouse=True)
def tmp_db(tmp_path):
    """每个测试用例使用独立的临时数据库"""
    init_db(str(tmp_path / "test.db"))


# ── JDCrawler 单元测试 ─────────────────────────────────────────────────────

class TestJDCrawler:

    def test_extract_sku_正常URL(self):
        crawler = JDCrawler()
        assert crawler._extract_sku("https://item.jd.com/100012043978.html") == "100012043978"

    def test_extract_sku_无效URL返回None(self):
        crawler = JDCrawler()
        assert crawler._extract_sku("https://www.baidu.com/") is None

    def test_crawl_返回正确价格和名称(self):
        """mock 网络请求，验证价格解析和 ProductInfo 组装"""
        # 模拟京东价格接口响应
        mock_price_resp = MagicMock()
        mock_price_resp.json.return_value = [{"id": "J_100012043978", "p": "2888.00", "m": "3299.00"}]
        mock_price_resp.raise_for_status = MagicMock()

        # 模拟商品页 HTML 响应
        mock_name_resp = MagicMock()
        mock_name_resp.text = '<html><body><div class="sku-name">华为 MateBook X Pro 2024</div></body></html>'
        mock_name_resp.raise_for_status = MagicMock()

        with patch("httpx.get", side_effect=[mock_price_resp, mock_name_resp]):
            crawler = JDCrawler()
            info = crawler.crawl("https://item.jd.com/100012043978.html")

        assert info.price == 2888.00
        assert info.name == "华为 MateBook X Pro 2024"
        assert info.currency == "CNY"
        assert info.is_available is True

    def test_crawl_价格接口异常抛出CrawlerError(self):
        """价格接口连续失败后应抛出异常（不静默吞掉）"""
        import httpx

        with patch("httpx.get", side_effect=httpx.ConnectError("连接拒绝")):
            crawler = JDCrawler()
            with pytest.raises(httpx.ConnectError):
                crawler.crawl("https://item.jd.com/100012043978.html")

    def test_crawl_无效URL抛出CrawlerError(self):
        crawler = JDCrawler()
        with pytest.raises(CrawlerError):
            crawler.crawl("https://www.baidu.com/")


# ── 爬虫 → DB 写入集成测试 ─────────────────────────────────────────────────

class TestCrawlToDB:

    def test_完整链路_爬取结果写入DB后可查询(self):
        mock_price_resp = MagicMock()
        mock_price_resp.json.return_value = [{"id": "J_123", "p": "1999.00"}]
        mock_price_resp.raise_for_status = MagicMock()

        mock_name_resp = MagicMock()
        mock_name_resp.text = '<html><title>测试商品_京东</title></html>'
        mock_name_resp.raise_for_status = MagicMock()

        url = "https://item.jd.com/123456.html"

        # 1. 添加商品
        with get_session() as s:
            p_repo = ProductRepository(s)
            product = p_repo.add(url=url, platform="jd")

        # 2. 爬取并写入价格
        with patch("httpx.get", side_effect=[mock_price_resp, mock_name_resp]):
            crawler = JDCrawler()
            info = crawler.crawl(url)

        with get_session() as s:
            PriceRepository(s).add_record(product.id, info.price)

        # 3. 验证可以查询到价格
        with get_session() as s:
            latest = PriceRepository(s).get_latest(product.id)
            assert latest is not None
            assert latest.price == 1999.00

        # 4. 验证最低价统计
        with get_session() as s:
            lowest = PriceRepository(s).get_lowest_price(product.id)
            assert lowest == 1999.00
