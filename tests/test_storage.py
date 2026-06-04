"""
存储层集成测试：覆盖 ProductRepository 和 PriceRepository 的完整操作。
运行：python -m pytest tests/test_storage.py -v
"""

import pytest

from storage.database import init_db, get_session
from storage.repository import ProductRepository, PriceRepository


@pytest.fixture(autouse=True)
def tmp_db(tmp_path):
    init_db(str(tmp_path / "test.db"))


# ── ProductRepository ──────────────────────────────────────────────────────

class TestProductRepository:

    def test_add_并返回带id的对象(self):
        with get_session() as s:
            p = ProductRepository(s).add(
                url="https://item.jd.com/100.html",
                platform="jd",
                target_price=999.0,
            )
        assert p.id is not None
        assert p.platform == "jd"
        assert p.target_price == 999.0
        assert p.is_active is True

    def test_add_重复URL抛出异常(self):
        url = "https://item.jd.com/100.html"
        with get_session() as s:
            ProductRepository(s).add(url=url, platform="jd")
        with pytest.raises(Exception):
            with get_session() as s:
                ProductRepository(s).add(url=url, platform="jd")

    def test_get_by_id_存在(self):
        with get_session() as s:
            p = ProductRepository(s).add(url="https://item.jd.com/200.html", platform="jd")
            pid = p.id
        with get_session() as s:
            found = ProductRepository(s).get_by_id(pid)
        assert found is not None
        assert found.id == pid

    def test_get_by_id_不存在返回None(self):
        with get_session() as s:
            assert ProductRepository(s).get_by_id(99999) is None

    def test_get_by_url_精确匹配(self):
        url = "https://item.jd.com/300.html"
        with get_session() as s:
            ProductRepository(s).add(url=url, platform="jd")
        with get_session() as s:
            found = ProductRepository(s).get_by_url(url)
        assert found is not None

    def test_get_by_url_不存在返回None(self):
        with get_session() as s:
            assert ProductRepository(s).get_by_url("https://not-exist.com") is None

    def test_list_all_返回所有商品(self):
        urls = [f"https://item.jd.com/{i}.html" for i in range(3)]
        for url in urls:
            with get_session() as s:
                ProductRepository(s).add(url=url, platform="jd")
        with get_session() as s:
            products = ProductRepository(s).list_all()
        assert len(products) == 3

    def test_list_active_只返回激活商品(self):
        with get_session() as s:
            p1 = ProductRepository(s).add(url="https://item.jd.com/1.html", platform="jd")
            p2 = ProductRepository(s).add(url="https://item.jd.com/2.html", platform="jd")
            pid2 = p2.id
        with get_session() as s:
            ProductRepository(s).deactivate(pid2)
        with get_session() as s:
            active = ProductRepository(s).list_active()
        assert len(active) == 1
        assert active[0].id == p1.id

    def test_update_name_写入后可查询(self):
        with get_session() as s:
            p = ProductRepository(s).add(url="https://item.jd.com/4.html", platform="jd")
            pid = p.id
        with get_session() as s:
            ProductRepository(s).update_name(pid, "华为笔记本 Pro")
        with get_session() as s:
            found = ProductRepository(s).get_by_id(pid)
        assert found.name == "华为笔记本 Pro"

    def test_update_target_price_写入后可查询(self):
        with get_session() as s:
            p = ProductRepository(s).add(url="https://item.jd.com/5.html", platform="jd")
            pid = p.id
        with get_session() as s:
            ProductRepository(s).update_target_price(pid, 2888.0)
        with get_session() as s:
            found = ProductRepository(s).get_by_id(pid)
        assert found.target_price == 2888.0

    def test_deactivate_设置is_active为False(self):
        with get_session() as s:
            p = ProductRepository(s).add(url="https://item.jd.com/6.html", platform="jd")
            pid = p.id
        with get_session() as s:
            ProductRepository(s).deactivate(pid)
        with get_session() as s:
            found = ProductRepository(s).get_by_id(pid)
        assert found.is_active is False


# ── PriceRepository ────────────────────────────────────────────────────────

class TestPriceRepository:

    def _product_id(self) -> int:
        with get_session() as s:
            p = ProductRepository(s).add(url="https://item.jd.com/test.html", platform="jd")
            return p.id

    def test_add_record_并返回带id记录(self):
        pid = self._product_id()
        with get_session() as s:
            rec = PriceRepository(s).add_record(pid, price=1999.0)
        assert rec.id is not None
        assert rec.price == 1999.0
        assert rec.currency == "CNY"
        assert rec.is_available is True

    def test_get_latest_返回最后写入的记录(self):
        pid = self._product_id()
        for price in [3000.0, 2800.0, 2600.0]:
            with get_session() as s:
                PriceRepository(s).add_record(pid, price)
        with get_session() as s:
            latest = PriceRepository(s).get_latest(pid)
        assert latest.price == 2600.0

    def test_get_latest_无记录返回None(self):
        pid = self._product_id()
        with get_session() as s:
            assert PriceRepository(s).get_latest(pid) is None

    def test_get_history_按时间倒序(self):
        pid = self._product_id()
        for price in [1000.0, 2000.0, 3000.0]:
            with get_session() as s:
                PriceRepository(s).add_record(pid, price)
        with get_session() as s:
            history = PriceRepository(s).get_history(pid)
        # 倒序：最新的在前
        assert history[0].price == 3000.0
        assert history[-1].price == 1000.0

    def test_get_history_limit参数生效(self):
        pid = self._product_id()
        for i in range(10):
            with get_session() as s:
                PriceRepository(s).add_record(pid, float(i * 100))
        with get_session() as s:
            history = PriceRepository(s).get_history(pid, limit=3)
        assert len(history) == 3

    def test_get_lowest_price_返回最低值(self):
        pid = self._product_id()
        for price in [3000.0, 1500.0, 2500.0]:
            with get_session() as s:
                PriceRepository(s).add_record(pid, price)
        with get_session() as s:
            assert PriceRepository(s).get_lowest_price(pid) == 1500.0

    def test_get_highest_price_返回最高值(self):
        pid = self._product_id()
        for price in [3000.0, 1500.0, 2500.0]:
            with get_session() as s:
                PriceRepository(s).add_record(pid, price)
        with get_session() as s:
            assert PriceRepository(s).get_highest_price(pid) == 3000.0

    def test_get_average_price_计算正确(self):
        pid = self._product_id()
        for price in [1000.0, 2000.0, 3000.0]:
            with get_session() as s:
                PriceRepository(s).add_record(pid, price)
        with get_session() as s:
            avg = PriceRepository(s).get_average_price(pid)
        assert abs(avg - 2000.0) < 0.01

    def test_无记录时统计函数均返回None(self):
        pid = self._product_id()
        with get_session() as s:
            pr = PriceRepository(s)
            assert pr.get_lowest_price(pid) is None
            assert pr.get_highest_price(pid) is None
            assert pr.get_average_price(pid) is None

    def test_不同商品价格互不干扰(self):
        with get_session() as s:
            p1 = ProductRepository(s).add(url="https://item.jd.com/a.html", platform="jd")
            p2 = ProductRepository(s).add(url="https://item.jd.com/b.html", platform="jd")
        with get_session() as s:
            PriceRepository(s).add_record(p1.id, 100.0)
            PriceRepository(s).add_record(p2.id, 999.0)
        with get_session() as s:
            assert PriceRepository(s).get_lowest_price(p1.id) == 100.0
            assert PriceRepository(s).get_lowest_price(p2.id) == 999.0
