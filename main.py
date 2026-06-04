#!/usr/bin/env python3
"""商品价格爬虫 - 命令行入口"""

import argparse
import sys

# Windows 终端默认 GBK 编码，强制切换为 UTF-8 避免中文乱码
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from config.loader import get_settings
from utils.helpers import detect_platform, format_price
from utils.logger import logger
from storage.database import init_db, get_session
from storage.repository import PriceRepository, ProductRepository
from scheduler.tasks import run_crawl_job, start_scheduler
from analysis.tracker import get_summary
from analysis.chart import generate_chart


def cmd_add(args):
    """添加监控商品到数据库"""
    url: str = args.url.strip()
    platform = detect_platform(url)

    with get_session() as session:
        repo = ProductRepository(session)
        existing = repo.get_by_url(url)
        if existing:
            print(f"商品已存在（ID={existing.id}），跳过添加。")
            logger.warning(f"重复添加，已存在 product_id={existing.id}")
            return
        product = repo.add(url=url, platform=platform, target_price=args.target_price)
        logger.info(f"新增商品 id={product.id} platform={platform} target={args.target_price}")

    print(f"已添加 [ID={product.id}] 平台={platform}  URL={url}")
    if args.target_price:
        print(f"目标价格：{format_price(args.target_price)}")


def cmd_run(args):
    """立即触发一次抓取，结果写入数据库"""
    logger.info(f"手动触发抓取，product_id={args.product_id or '全部'}")

    ok, fail = run_crawl_job(product_id=args.product_id)

    # run_crawl_job 只写日志，这里补充终端输出
    if ok + fail == 0:
        print("没有可抓取的商品，请先用 `crawler add <URL>` 添加。")
        return

    # 从 DB 读取最新结果展示给用户
    with get_session() as session:
        p_repo = ProductRepository(session)
        products = (
            [p_repo.get_by_id(args.product_id)]
            if args.product_id
            else p_repo.list_active()
        )
        products = [p for p in products if p is not None]

    for product in products:
        with get_session() as session:
            latest = PriceRepository(session).get_latest(product.id)
        if latest:
            price_str = format_price(latest.price)
            name = product.name or product.url[:55]
            print(f"  [完成] ID={product.id}  {price_str}  {name}")
        else:
            print(f"  [失败] ID={product.id}  {product.url[:55]}")

    print(f"\n完成：成功 {ok} 个，失败/跳过 {fail} 个。")


def cmd_list(args):
    """列出所有监控商品及最新价格"""
    with get_session() as session:
        products = ProductRepository(session).list_all()

    if not products:
        print("暂无监控商品，使用 `crawler add <URL>` 添加。")
        return

    print(f"{'ID':<5} {'平台':<10} {'状态':<6} {'最新价':<12} {'目标价':<12} {'名称/URL'}")
    print("-" * 80)
    for p in products:
        with get_session() as session:
            latest = PriceRepository(session).get_latest(p.id)
        latest_price = format_price(latest.price) if latest else "未抓取"
        target = format_price(p.target_price) if p.target_price else "—"
        status = "监控中" if p.is_active else "已停止"
        display = p.name or p.url[:50]
        print(f"{p.id:<5} {p.platform or '?':<10} {status:<6} {latest_price:<12} {target:<12} {display}")


def cmd_chart(args):
    """生成价格走势图并打印统计摘要"""
    pid = args.product_id

    # 先打印统计摘要
    try:
        summary = get_summary(pid)
        print(f"\n── 价格统计：{summary.product_name or f'ID={pid}'} ──")
        print(f"  当前价格：{format_price(summary.current_price) if summary.current_price else '未抓取'}")
        print(f"  历史最低：{format_price(summary.lowest_price) if summary.lowest_price else '—'}")
        print(f"  历史最高：{format_price(summary.highest_price) if summary.highest_price else '—'}")
        print(f"  历史均价：{format_price(summary.average_price) if summary.average_price else '—'}")
        if summary.drop_from_highest is not None:
            print(f"  相对最高降幅：{summary.drop_from_highest:.1f}%")
        print(f"  历史记录数：{summary.total_records} 条")
    except ValueError as e:
        print(f"错误：{e}")
        return

    # 生成图表
    try:
        path = generate_chart(pid, output_dir="data")
        print(f"\n图表已生成：{path}")
    except ValueError as e:
        print(f"\n图表生成失败：{e}")


def cmd_schedule(args):
    """启动定时调度器，持续运行直到 Ctrl+C"""
    cfg = get_settings().scheduler
    interval = args.interval or cfg.interval_minutes
    run_now = not args.no_startup

    logger.info(f"启动调度器：每 {interval} 分钟执行，首次立即运行={run_now}")
    print(f"调度器已启动（间隔 {interval} 分钟），按 Ctrl+C 退出。")

    start_scheduler(interval_minutes=interval, run_on_startup=run_now)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="crawler",
        description="商品价格爬虫 - 监控电商平台价格变动",
    )
    sub = parser.add_subparsers(dest="command", metavar="<命令>")

    # add：添加监控商品
    p_add = sub.add_parser("add", help="添加监控商品")
    p_add.add_argument("url", help="商品页面 URL")
    p_add.add_argument(
        "--target-price", type=float, default=None,
        metavar="PRICE", help="目标价格（低于此价时通知）",
    )
    p_add.set_defaults(func=cmd_add)

    # run：立即抓取一次
    p_run = sub.add_parser("run", help="立即执行一次抓取")
    p_run.add_argument(
        "--id", dest="product_id", type=int, default=None,
        metavar="ID", help="指定商品 ID（省略则抓取全部）",
    )
    p_run.set_defaults(func=cmd_run)

    # list：列出监控商品
    p_list = sub.add_parser("list", help="列出所有监控商品")
    p_list.set_defaults(func=cmd_list)

    # chart：生成走势图
    p_chart = sub.add_parser("chart", help="生成价格走势图")
    p_chart.add_argument("product_id", type=int, metavar="ID", help="商品 ID")
    p_chart.set_defaults(func=cmd_chart)

    # schedule：启动定时调度
    p_schedule = sub.add_parser("schedule", help="启动定时调度器（持续运行）")
    p_schedule.add_argument(
        "--interval", type=int, default=None,
        metavar="MIN", help="抓取间隔（分钟），默认读取 settings.yaml",
    )
    p_schedule.add_argument(
        "--no-startup", action="store_true",
        help="启动时不立即执行首轮抓取",
    )
    p_schedule.set_defaults(func=cmd_schedule)

    return parser


def main():
    cfg = get_settings()
    init_db(cfg.database.path)

    parser = _build_parser()
    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    args.func(args)


if __name__ == "__main__":
    main()
