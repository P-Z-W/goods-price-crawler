"""
阶段7验证测试：价格统计分析 + 图表生成。
运行：python -m pytest tests/test_phase7.py -v
"""

from datetime import datetime, timedelta

import pytest

from analysis.tracker import get_summary, is_at_lowest
from analysis.chart import generate_chart
from storage.database import init_db, get_session
from storage.repository import ProductRepository, PriceRepository


@pytest.fixture(autouse=True)
def tmp_db(tmp_path):
    init_db(str(tmp_path / "test.db"))


def _setup_product_with_prices(prices: list[float], target_price: float | None = None) -> int:
    """创建商品并写入多条价格记录（按时间间隔模拟历史数据）"""
    with get_session() as s:
        product = ProductRepository(s).add(
            url="https://item.jd.com/test.html",
            platform="jd",
            target_price=target_price,
        )
        ProductRepository(s).update_name(product.id, "测试笔记本")
        pid = product.id

    base_time = datetime(2026, 1, 1, 10, 0, 0)
    for i, price in enumerate(prices):
        record_time = base_time + timedelta(hours=i * 6)
        with get_session() as s:
            rec = PriceRepository(s).add_record(pid, price)
            # 手动调整 recorded_at 以模拟真实时间序列
            rec.recorded_at = record_time

    return pid


# ── PriceSummary 统计测试 ────────────────────────────────────────────────────

class TestGetSummary:

    def test_基本统计正确(self):
        pid = _setup_product_with_prices([3000, 2800, 2500, 2700, 2600])
        s = get_summary(pid)

        assert s.product_id == pid
        assert s.product_name == "测试笔记本"
        assert s.current_price == 2600.0   # 最后写入的价格
        assert s.lowest_price == 2500.0
        assert s.highest_price == 3000.0
        assert s.total_records == 5

    def test_均价计算正确(self):
        pid = _setup_product_with_prices([1000.0, 2000.0, 3000.0])
        s = get_summary(pid)
        assert s.average_price == 2000.0

    def test_降幅计算正确(self):
        # 最高 3000，当前（最后写入）2400，降幅 = (3000-2400)/3000 * 100 = 20%
        pid = _setup_product_with_prices([3000, 2800, 2400])
        s = get_summary(pid)
        assert s.drop_from_highest == 20.0

    def test_无记录时当前价格为None(self):
        with get_session() as sess:
            p = ProductRepository(sess).add(url="https://item.jd.com/empty.html", platform="jd")
            pid = p.id
        s = get_summary(pid)
        assert s.current_price is None
        assert s.total_records == 0

    def test_商品不存在时抛出ValueError(self):
        with pytest.raises(ValueError, match="不存在"):
            get_summary(99999)


# ── is_at_lowest 判断测试 ────────────────────────────────────────────────────

class TestIsAtLowest:

    def test_当前价格等于最低价返回True(self):
        pid = _setup_product_with_prices([3000, 2500, 2000])
        assert is_at_lowest(pid) is True

    def test_当前价格高于最低价返回False(self):
        pid = _setup_product_with_prices([2000, 2500, 3000])
        assert is_at_lowest(pid) is False

    def test_无记录返回False(self):
        with get_session() as s:
            p = ProductRepository(s).add(url="https://item.jd.com/no.html", platform="jd")
            pid = p.id
        assert is_at_lowest(pid) is False


# ── 图表生成测试 ─────────────────────────────────────────────────────────────

class TestGenerateChart:

    def test_生成PNG文件(self, tmp_path):
        pid = _setup_product_with_prices([3000, 2800, 2600, 2500, 2700], target_price=2600)
        output = generate_chart(pid, output_dir=str(tmp_path))

        import os
        assert os.path.exists(output)
        assert output.endswith(f"chart_{pid}.png")
        # 文件大小合理（大于 10KB 说明图确实被画出来了）
        assert os.path.getsize(output) > 10_000

    def test_无记录时抛出ValueError(self, tmp_path):
        with get_session() as s:
            p = ProductRepository(s).add(url="https://item.jd.com/nodata.html", platform="jd")
            pid = p.id
        with pytest.raises(ValueError, match="无价格记录"):
            generate_chart(pid, output_dir=str(tmp_path))

    def test_商品不存在时抛出ValueError(self, tmp_path):
        with pytest.raises(ValueError, match="不存在"):
            generate_chart(99999, output_dir=str(tmp_path))
