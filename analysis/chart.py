from pathlib import Path

import matplotlib
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

from storage.database import get_session
from storage.repository import PriceRepository, ProductRepository
from utils.logger import logger

# 非交互式后端，不依赖 GUI 窗口（服务器/无桌面环境必须）
matplotlib.use("Agg")

# Windows 中文字体优先级（依次尝试，均不可用时退回 DejaVu Sans）
plt.rcParams["font.sans-serif"] = [
    "Microsoft YaHei", "SimHei", "SimSun", "Arial Unicode MS", "DejaVu Sans"
]
plt.rcParams["axes.unicode_minus"] = False  # 修复负号显示为方块的问题


def generate_chart(product_id: int, output_dir: str = "data") -> str:
    """
    生成指定商品的价格走势 PNG 图，返回文件绝对路径。
    :raises ValueError: 商品不存在或无价格记录
    """
    with get_session() as session:
        product = ProductRepository(session).get_by_id(product_id)
        if product is None:
            raise ValueError(f"商品 ID={product_id} 不存在")
        records = PriceRepository(session).get_history(product_id, limit=500)

    if not records:
        raise ValueError(f"商品 ID={product_id} 暂无价格记录，请先执行 `crawler run`")

    # get_history 按时间倒序返回，需要反转为正序
    records = list(reversed(records))
    dates = [r.recorded_at for r in records]
    prices = [r.price for r in records]

    fig, ax = plt.subplots(figsize=(12, 5))

    # 价格折线 + 填充区域
    ax.plot(dates, prices, color="#2196F3", linewidth=1.8, marker="o",
            markersize=4, label="实时价格", zorder=3)
    ax.fill_between(dates, prices, alpha=0.08, color="#2196F3")

    # 目标价参考线
    if product.target_price:
        ax.axhline(
            y=product.target_price, color="#F44336", linestyle="--",
            linewidth=1.2, label=f"目标价 ¥{product.target_price:.2f}", zorder=2,
        )

    # 历史最低价标注
    min_price = min(prices)
    min_idx = prices.index(min_price)
    ax.annotate(
        f"最低 ¥{min_price:.2f}",
        xy=(dates[min_idx], min_price),
        xytext=(15, 15), textcoords="offset points",
        fontsize=9, color="#4CAF50",
        arrowprops={"arrowstyle": "->", "color": "#4CAF50", "lw": 1.2},
        zorder=4,
    )

    # 历史最高价标注
    max_price = max(prices)
    max_idx = prices.index(max_price)
    ax.annotate(
        f"最高 ¥{max_price:.2f}",
        xy=(dates[max_idx], max_price),
        xytext=(15, -20), textcoords="offset points",
        fontsize=9, color="#FF9800",
        arrowprops={"arrowstyle": "->", "color": "#FF9800", "lw": 1.2},
        zorder=4,
    )

    title = (product.name or f"商品 ID={product_id}")[:45]
    ax.set_title(f"{title}  价格走势", fontsize=13, pad=12)
    ax.set_xlabel("时间", fontsize=10)
    ax.set_ylabel("价格 (¥)", fontsize=10)

    # X 轴日期格式：记录数多时只显示月/日
    if len(dates) > 30:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d"))
    else:
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%m-%d %H:%M"))
    plt.xticks(rotation=30, ha="right", fontsize=8)

    ax.legend(fontsize=9)
    ax.grid(True, alpha=0.25, linestyle="--")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"¥{v:,.0f}"))

    plt.tight_layout()

    output_path = Path(output_dir) / f"chart_{product_id}.png"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=130, bbox_inches="tight")
    plt.close(fig)

    logger.info(f"价格走势图已生成: {output_path}")
    return str(output_path.resolve())
