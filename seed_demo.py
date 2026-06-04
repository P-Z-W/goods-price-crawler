"""
演示数据填充脚本：模拟 3 个商品 30 天的价格历史，用于本地测试 list / chart 命令。
运行：python seed_demo.py
"""

import random
from datetime import datetime, timedelta

from config.loader import get_settings
from storage.database import init_db, get_session
from storage.repository import ProductRepository, PriceRepository

cfg = get_settings()
init_db(cfg.database.path)

PRODUCTS = [
    {
        "url": "https://item.jd.com/100012043978.html",
        "platform": "jd",
        "name": "华为 MateBook X Pro 2024 14.2英寸笔记本电脑",
        "target_price": 7999.0,
        "base_price": 8999.0,
        "volatility": 400.0,
    },
    {
        "url": "https://item.jd.com/100058974146.html",
        "platform": "jd",
        "name": "Apple iPhone 15 Pro 256GB 深空黑色",
        "target_price": 7500.0,
        "base_price": 8999.0,
        "volatility": 300.0,
    },
    {
        "url": "https://detail.tmall.com/item.htm?id=712345678",
        "platform": "taobao",
        "name": "索尼 WH-1000XM5 头戴式主动降噪蓝牙耳机",
        "target_price": 1800.0,
        "base_price": 2299.0,
        "volatility": 150.0,
    },
]

random.seed(42)
now = datetime.now()

for p_data in PRODUCTS:
    with get_session() as s:
        repo = ProductRepository(s)
        existing = repo.get_by_url(p_data["url"])
        if existing:
            print(f"已存在，跳过：{p_data['name'][:20]}")
            pid = existing.id
        else:
            p = repo.add(
                url=p_data["url"],
                platform=p_data["platform"],
                target_price=p_data["target_price"],
            )
            repo.update_name(p.id, p_data["name"])
            pid = p.id
            print(f"已创建 ID={pid}：{p_data['name'][:20]}")

    # 生成 30 天 × 每天 2 条的价格记录（模拟早晚两次抓取）
    price = p_data["base_price"]
    records = []
    for day in range(30):
        for tick in range(2):
            # 随机游走：价格有一定概率下跌（促销效果）
            change = random.gauss(0, p_data["volatility"] * 0.15)
            # 活动期（第 10-15 天）价格明显下跌
            if 10 <= day <= 15:
                change -= p_data["volatility"] * 0.12
            price = max(price + change, p_data["base_price"] * 0.6)
            t = now - timedelta(days=30 - day, hours=12 * tick)
            records.append((t, round(price, 2)))

    with get_session() as s:
        pr = PriceRepository(s)
        for t, price_val in records:
            rec = pr.add_record(pid, price_val)
            rec.recorded_at = t

    print(f"  → 已写入 {len(records)} 条价格记录")

print("\n数据填充完成！现在可以运行：")
print("  python main.py list")
print("  python main.py chart 1")
print("  python main.py chart 2")
print("  python main.py chart 3")
