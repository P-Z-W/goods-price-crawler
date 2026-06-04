from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger

from crawler import get_crawler
from notifier.base import PriceAlert
from storage.database import get_session
from storage.repository import PriceRepository, ProductRepository
from utils.logger import logger


def run_crawl_job(product_id: int | None = None) -> tuple[int, int]:
    """
    抓取商品最新价格并写入数据库，价格首次降至目标价以下时触发通知。
    product_id=None 时抓取全部活跃商品。
    返回 (成功数, 失败数)。
    """
    with get_session() as session:
        p_repo = ProductRepository(session)
        if product_id is not None:
            product = p_repo.get_by_id(product_id)
            products = [product] if product else []
        else:
            products = p_repo.list_active()

    if not products:
        logger.info("没有可抓取的活跃商品")
        return 0, 0

    ok, fail = 0, 0
    for product in products:
        crawler = get_crawler(product.platform or "")
        if not crawler:
            logger.warning(f"暂不支持平台 '{product.platform}'，跳过 id={product.id}")
            fail += 1
            continue

        try:
            # 记录本次抓取前的最新价（用于判断是否首次降至目标价以下）
            with get_session() as session:
                prev_record = PriceRepository(session).get_latest(product.id)
            prev_price = prev_record.price if prev_record else None

            info = crawler.crawl(product.url)

            with get_session() as session:
                PriceRepository(session).add_record(
                    product_id=product.id,
                    price=info.price,
                    currency=info.currency,
                    is_available=info.is_available,
                )
                if info.name and not product.name:
                    ProductRepository(session).update_name(product.id, info.name)

            logger.info(f"[OK] id={product.id} price={info.price} name={info.name!r}")

            # 仅当价格首次越过目标价阈值时发送通知，避免每轮重复推送
            if (
                product.target_price
                and info.price is not None
                and info.price <= product.target_price
                and (prev_price is None or prev_price > product.target_price)
            ):
                _send_alert(product, info.price)

            ok += 1
        except Exception as exc:
            logger.error(f"抓取失败 id={product.id}: {exc}")
            fail += 1

    logger.info(f"本轮抓取完成：成功 {ok}，失败 {fail}")
    return ok, fail


def _send_alert(product, current_price: float) -> None:
    """构建通知内容并通过所有已启用渠道发送"""
    with get_session() as session:
        lowest = PriceRepository(session).get_lowest_price(product.id)

    alert = PriceAlert(
        product_id=product.id,
        product_name=product.name or product.url,
        url=product.url,
        current_price=current_price,
        target_price=product.target_price,
        lowest_price=lowest,
    )

    for notifier in _build_notifiers():
        notifier.send(alert)


def _build_notifiers() -> list:
    """根据 settings.yaml 配置构建已启用的通知器列表"""
    from config.loader import get_settings
    from notifier.email_notifier import EmailNotifier
    from notifier.webhook_notifier import DingTalkNotifier, WeComNotifier, TelegramNotifier

    cfg = get_settings().notifier
    notifiers = []

    if cfg.email.enabled:
        notifiers.append(EmailNotifier(
            smtp_host=cfg.email.smtp_host,
            smtp_port=cfg.email.smtp_port,
            sender=cfg.email.sender,
            recipients=cfg.email.recipients,
        ))

    if cfg.webhook.enabled:
        wtype = cfg.webhook.type
        if wtype == "dingtalk":
            notifiers.append(DingTalkNotifier())
        elif wtype == "wecom":
            notifiers.append(WeComNotifier())
        elif wtype == "telegram":
            notifiers.append(TelegramNotifier())

    return notifiers


def start_scheduler(interval_minutes: int = 60, run_on_startup: bool = True) -> None:
    """启动阻塞式定时调度器，Ctrl+C 可安全退出"""
    scheduler = BlockingScheduler(timezone="Asia/Shanghai")
    scheduler.add_job(
        run_crawl_job,
        trigger=IntervalTrigger(minutes=interval_minutes),
        id="crawl_all",
        name="全量商品价格抓取",
        replace_existing=True,
    )

    logger.info(f"调度器启动，每 {interval_minutes} 分钟抓取一次")

    if run_on_startup:
        logger.info("首轮立即执行...")
        run_crawl_job()

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("调度器已停止")
