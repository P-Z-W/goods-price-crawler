import os

import httpx
from dotenv import load_dotenv

from notifier.base import BaseNotifier, PriceAlert
from utils.logger import logger

load_dotenv()


class DingTalkNotifier(BaseNotifier):
    """钉钉自定义机器人 Webhook 通知（Markdown 消息）"""

    def __init__(self, webhook_url: str = "") -> None:
        # 优先使用构造参数，否则读取环境变量
        self.url = webhook_url or os.getenv("WEBHOOK_URL", "")

    def send(self, alert: PriceAlert) -> bool:
        if not self.url:
            logger.warning("[DingTalk] WEBHOOK_URL 未配置，跳过通知")
            return False

        lowest_str = f"¥{alert.lowest_price:.2f}" if alert.lowest_price else "暂无"
        content = (
            f"## 商品降价提醒\n\n"
            f"**{alert.product_name}**\n\n"
            f"- 当前价格：<font color='#FF0000'>**¥{alert.current_price:.2f}**</font>\n"
            f"- 您的目标价：¥{alert.target_price:.2f}\n"
            f"- 历史最低：{lowest_str}\n\n"
            f"[立即查看商品]({alert.url})"
        )
        payload = {
            "msgtype": "markdown",
            "markdown": {"title": "商品降价提醒", "text": content},
        }

        try:
            resp = httpx.post(self.url, json=payload, timeout=10)
            resp.raise_for_status()
            result = resp.json()
            if result.get("errcode") == 0:
                logger.info(f"[DingTalk] 通知已发送：{alert.product_name}")
                return True
            logger.warning(f"[DingTalk] 接口返回错误: {result}")
            return False
        except Exception as exc:
            logger.error(f"[DingTalk] 发送失败: {exc}")
            return False


class WeComNotifier(BaseNotifier):
    """企业微信群机器人 Webhook 通知（Markdown 消息）"""

    def __init__(self, webhook_url: str = "") -> None:
        self.url = webhook_url or os.getenv("WEBHOOK_URL", "")

    def send(self, alert: PriceAlert) -> bool:
        if not self.url:
            logger.warning("[WeCom] WEBHOOK_URL 未配置，跳过通知")
            return False

        lowest_str = f"¥{alert.lowest_price:.2f}" if alert.lowest_price else "暂无"
        content = (
            f"## 商品降价提醒\n"
            f"> 商品：**{alert.product_name}**\n"
            f"> 当前价格：<font color=\"warning\">**¥{alert.current_price:.2f}**</font>\n"
            f"> 目标价格：¥{alert.target_price:.2f}\n"
            f"> 历史最低：{lowest_str}\n"
            f"> [立即查看]({alert.url})"
        )
        payload = {"msgtype": "markdown", "markdown": {"content": content}}

        try:
            resp = httpx.post(self.url, json=payload, timeout=10)
            resp.raise_for_status()
            result = resp.json()
            if result.get("errcode") == 0:
                logger.info(f"[WeCom] 通知已发送：{alert.product_name}")
                return True
            logger.warning(f"[WeCom] 接口返回错误: {result}")
            return False
        except Exception as exc:
            logger.error(f"[WeCom] 发送失败: {exc}")
            return False


class TelegramNotifier(BaseNotifier):
    """Telegram Bot API 通知（HTML 格式消息）"""

    def __init__(self) -> None:
        self.token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = os.getenv("TELEGRAM_CHAT_ID", "")

    def send(self, alert: PriceAlert) -> bool:
        if not self.token or not self.chat_id:
            logger.warning("[Telegram] BOT_TOKEN 或 CHAT_ID 未配置，跳过通知")
            return False

        lowest_str = f"¥{alert.lowest_price:.2f}" if alert.lowest_price else "暂无"
        text = (
            f"<b>商品降价提醒</b>\n\n"
            f"商品：{alert.product_name}\n"
            f"当前价格：<b>¥{alert.current_price:.2f}</b>\n"
            f"目标价格：¥{alert.target_price:.2f}\n"
            f"历史最低：{lowest_str}\n"
            f'<a href="{alert.url}">立即查看</a>'
        )
        api_url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        payload = {"chat_id": self.chat_id, "text": text, "parse_mode": "HTML"}

        try:
            resp = httpx.post(api_url, json=payload, timeout=10)
            resp.raise_for_status()
            logger.info(f"[Telegram] 通知已发送：{alert.product_name}")
            return True
        except Exception as exc:
            logger.error(f"[Telegram] 发送失败: {exc}")
            return False
