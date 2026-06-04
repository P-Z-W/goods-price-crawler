"""
阶段4验证测试：调度任务函数 + 配置加载器。
运行：python -m pytest tests/test_phase4.py -v
"""

from unittest.mock import patch, MagicMock

import pytest

from config.loader import get_settings
from storage.database import init_db, get_session
from storage.repository import ProductRepository, PriceRepository
from scheduler.tasks import run_crawl_job
from crawler.base import ProductInfo


@pytest.fixture(autouse=True)
def tmp_db(tmp_path):
    init_db(str(tmp_path / "test.db"))
    # 清除 lru_cache 防止测试间互相污染
    get_settings.cache_clear()


# ── 配置加载器测试 ─────────────────────────────────────────────────────────

class TestSettings:

    def test_默认值加载正确(self):
        cfg = get_settings()
        assert cfg.database.path == "data/prices.db"
        assert cfg.scheduler.interval_minutes == 60
        assert cfg.scheduler.run_on_startup is True
        assert cfg.crawler.max_retries == 3
        assert cfg.notifier.email.enabled is False


# ── 调度任务测试 ───────────────────────────────────────────────────────────

class TestRunCrawlJob:

    def _add_product(self, url: str, platform: str) -> int:
        with get_session() as s:
            p = ProductRepository(s).add(url=url, platform=platform)
            return p.id

    def test_无商品时返回0_0(self):
        ok, fail = run_crawl_job()
        assert (ok, fail) == (0, 0)

    def test_成功抓取写入价格记录(self):
        pid = self._add_product("https://item.jd.com/100012043978.html", "jd")

        mock_crawler = MagicMock()
        mock_crawler.crawl.return_value = ProductInfo(
            price=2888.0, name="测试商品", currency="CNY", is_available=True
        )

        with patch("scheduler.tasks.get_crawler", return_value=mock_crawler):
            ok, fail = run_crawl_job()

        assert ok == 1 and fail == 0

        with get_session() as s:
            latest = PriceRepository(s).get_latest(pid)
            assert latest is not None
            assert latest.price == 2888.0

    def test_名称回填到商品表(self):
        pid = self._add_product("https://item.jd.com/100012043978.html", "jd")

        mock_crawler = MagicMock()
        mock_crawler.crawl.return_value = ProductInfo(price=1999.0, name="华为笔记本")

        with patch("scheduler.tasks.get_crawler", return_value=mock_crawler):
            run_crawl_job()

        with get_session() as s:
            product = ProductRepository(s).get_by_id(pid)
            assert product.name == "华为笔记本"

    def test_不支持的平台计入失败(self):
        self._add_product("https://detail.tmall.com/item.htm?id=1", "taobao")

        # taobao 爬虫尚未实现，get_crawler 返回 None
        ok, fail = run_crawl_job()
        assert ok == 0 and fail == 1

    def test_爬虫抛异常时计入失败不中断其他商品(self):
        pid1 = self._add_product("https://item.jd.com/111.html", "jd")
        pid2 = self._add_product("https://item.jd.com/222.html", "jd")

        call_count = 0

        def mock_crawl(url):
            nonlocal call_count
            call_count += 1
            if "111" in url:
                raise RuntimeError("模拟网络错误")
            return ProductInfo(price=999.0)

        mock_crawler = MagicMock()
        mock_crawler.crawl.side_effect = mock_crawl

        with patch("scheduler.tasks.get_crawler", return_value=mock_crawler):
            ok, fail = run_crawl_job()

        assert ok == 1 and fail == 1
        assert call_count == 2  # 两个商品都尝试了

    def test_指定product_id只抓该商品(self):
        pid1 = self._add_product("https://item.jd.com/111.html", "jd")
        pid2 = self._add_product("https://item.jd.com/222.html", "jd")

        mock_crawler = MagicMock()
        mock_crawler.crawl.return_value = ProductInfo(price=500.0)

        with patch("scheduler.tasks.get_crawler", return_value=mock_crawler):
            ok, fail = run_crawl_job(product_id=pid1)

        assert ok == 1
        # pid2 没被抓取，无价格记录
        with get_session() as s:
            assert PriceRepository(s).get_latest(pid2) is None
