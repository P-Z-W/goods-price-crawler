from datetime import datetime
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from .models import PriceRecord, Product


class ProductRepository:
    """商品表的增删查操作"""

    def __init__(self, session: Session) -> None:
        self._s = session

    def add(
        self,
        url: str,
        platform: str | None = None,
        target_price: float | None = None,
    ) -> Product:
        """新增监控商品，返回持久化后的对象"""
        product = Product(url=url, platform=platform, target_price=target_price)
        self._s.add(product)
        self._s.flush()  # 让 id 生效，无需完整 commit
        return product

    def get_by_id(self, product_id: int) -> Optional[Product]:
        return self._s.get(Product, product_id)

    def get_by_url(self, url: str) -> Optional[Product]:
        return self._s.query(Product).filter(Product.url == url).first()

    def list_all(self) -> list[Product]:
        return self._s.query(Product).order_by(Product.id).all()

    def list_active(self) -> list[Product]:
        return (
            self._s.query(Product)
            .filter(Product.is_active == True)
            .order_by(Product.id)
            .all()
        )

    def update_name(self, product_id: int, name: str) -> None:
        product = self.get_by_id(product_id)
        if product:
            product.name = name
            product.updated_at = datetime.utcnow()

    def update_target_price(self, product_id: int, target_price: float) -> None:
        product = self.get_by_id(product_id)
        if product:
            product.target_price = target_price
            product.updated_at = datetime.utcnow()

    def deactivate(self, product_id: int) -> None:
        """停止监控某商品（软删除）"""
        product = self.get_by_id(product_id)
        if product:
            product.is_active = False


class PriceRepository:
    """价格记录表的增查操作"""

    def __init__(self, session: Session) -> None:
        self._s = session

    def add_record(
        self,
        product_id: int,
        price: float,
        currency: str = "CNY",
        is_available: bool = True,
    ) -> PriceRecord:
        """写入一条价格记录"""
        record = PriceRecord(
            product_id=product_id,
            price=price,
            currency=currency,
            is_available=is_available,
        )
        self._s.add(record)
        self._s.flush()
        return record

    def get_latest(self, product_id: int) -> Optional[PriceRecord]:
        """获取最近一次抓取的价格记录"""
        return (
            self._s.query(PriceRecord)
            .filter(PriceRecord.product_id == product_id)
            .order_by(PriceRecord.recorded_at.desc())
            .first()
        )

    def get_history(self, product_id: int, limit: int = 100) -> list[PriceRecord]:
        """按时间倒序返回历史记录"""
        return (
            self._s.query(PriceRecord)
            .filter(PriceRecord.product_id == product_id)
            .order_by(PriceRecord.recorded_at.desc())
            .limit(limit)
            .all()
        )

    def get_lowest_price(self, product_id: int) -> Optional[float]:
        """返回历史最低价，无记录时返回 None"""
        return (
            self._s.query(func.min(PriceRecord.price))
            .filter(PriceRecord.product_id == product_id)
            .scalar()
        )

    def get_average_price(self, product_id: int) -> Optional[float]:
        """返回历史均价，无记录时返回 None"""
        return (
            self._s.query(func.avg(PriceRecord.price))
            .filter(PriceRecord.product_id == product_id)
            .scalar()
        )

    def get_highest_price(self, product_id: int) -> Optional[float]:
        """返回历史最高价，无记录时返回 None"""
        return (
            self._s.query(func.max(PriceRecord.price))
            .filter(PriceRecord.product_id == product_id)
            .scalar()
        )
