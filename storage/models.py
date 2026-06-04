from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Product(Base):
    """监控商品表：每条记录对应一个被追踪的商品 URL"""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    url: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 平台标识：jd / taobao / amazon / unknown
    platform: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 目标价格，低于此值时触发通知；为 None 表示仅记录不通知
    target_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )

    price_records: Mapped[list["PriceRecord"]] = relationship(
        "PriceRecord", back_populates="product", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Product id={self.id} platform={self.platform} name={self.name!r}>"


class PriceRecord(Base):
    """价格记录表：每次成功抓取后写入一条记录"""

    __tablename__ = "price_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id"), nullable=False, index=True
    )
    price: Mapped[float] = mapped_column(Float, nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="CNY")
    # 商品当前是否有货（缺货时价格无参考意义）
    is_available: Mapped[bool] = mapped_column(Boolean, default=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    product: Mapped["Product"] = relationship("Product", back_populates="price_records")

    def __repr__(self) -> str:
        return f"<PriceRecord product_id={self.product_id} price={self.price} at={self.recorded_at}>"
