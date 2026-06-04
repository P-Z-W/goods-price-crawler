from dataclasses import dataclass

from storage.database import get_session
from storage.repository import PriceRepository, ProductRepository


@dataclass
class PriceSummary:
    """商品价格统计摘要"""
    product_id: int
    product_name: str | None
    current_price: float | None
    lowest_price: float | None
    highest_price: float | None
    average_price: float | None
    total_records: int
    # 相对历史最高价的降幅百分比（正数表示降价）
    drop_from_highest: float | None


def get_summary(product_id: int) -> PriceSummary:
    """
    查询指定商品的价格统计摘要。
    :raises ValueError: 商品不存在时
    """
    with get_session() as session:
        product = ProductRepository(session).get_by_id(product_id)
        if product is None:
            raise ValueError(f"商品 ID={product_id} 不存在")

        pr = PriceRepository(session)
        latest = pr.get_latest(product_id)
        lowest = pr.get_lowest_price(product_id)
        highest = pr.get_highest_price(product_id)
        average = pr.get_average_price(product_id)
        history = pr.get_history(product_id, limit=10000)

    current = latest.price if latest else None

    drop = None
    if highest and current is not None and highest > 0:
        drop = round((highest - current) / highest * 100, 2)

    return PriceSummary(
        product_id=product_id,
        product_name=product.name,
        current_price=current,
        lowest_price=lowest,
        highest_price=highest,
        average_price=round(average, 2) if average else None,
        total_records=len(history),
        drop_from_highest=drop,
    )


def is_at_lowest(product_id: int, tolerance: float = 0.01) -> bool:
    """
    判断当前价格是否处于历史最低（误差在 tolerance 以内）。
    tolerance=0.01 表示允许 1% 的误差。
    """
    with get_session() as session:
        pr = PriceRepository(session)
        latest = pr.get_latest(product_id)
        lowest = pr.get_lowest_price(product_id)

    if latest is None or lowest is None:
        return False

    return latest.price <= lowest * (1 + tolerance)
