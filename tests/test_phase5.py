"""
阶段5验证测试：通知模块 + 调度任务降价触发逻辑。
运行：python -m pytest tests/test_phase5.py -v
"""

from unittest.mock import MagicMock, patch

import pytest

from notifier.base import PriceAlert
from notifier.email_notifier import EmailNotifier
from notifier.webhook_notifier import DingTalkNotifier, TelegramNotifier
from crawler.base import ProductInfo
from storage.database import init_db, get_session
from storage.repository import ProductRepository, PriceRepository
from scheduler.tasks import run_crawl_job


@pytest.fixture(autouse=True)
def tmp_db(tmp_path):
    init_db(str(tmp_path / "test.db"))


# ── 邮件通知单元测试 ──────────────────────────────────────────────────────

class TestEmailNotifier:

    def _alert(self):
        return PriceAlert(
            product_id=1, product_name="测试商品", url="https://example.com",
            current_price=199.0, target_price=200.0, lowest_price=180.0,
        )

    def test_无密码时返回False(self):
        notifier = EmailNotifier("smtp.test.com", 587, "a@b.com", ["c@d.com"])
        with patch.dict("os.environ", {"EMAIL_PASSWORD": ""}):
            result = notifier.send(self._alert())
        assert result is False

    def test_无收件人时返回False(self):
        notifier = EmailNotifier("smtp.test.com", 587, "a@b.com", [])
        with patch.dict("os.environ", {"EMAIL_PASSWORD": "secret"}):
            result = notifier.send(self._alert())
        assert result is False

    def test_SMTP发送成功返回True(self):
        notifier = EmailNotifier("smtp.test.com", 587, "a@b.com", ["c@d.com"])
        mock_smtp = MagicMock()
        mock_smtp.__enter__ = MagicMock(return_value=mock_smtp)
        mock_smtp.__exit__ = MagicMock(return_value=False)

        with patch.dict("os.environ", {"EMAIL_PASSWORD": "secret"}):
            with patch("smtplib.SMTP", return_value=mock_smtp):
                result = notifier.send(self._alert())

        assert result is True
        mock_smtp.sendmail.assert_called_once()

    def test_SMTP异常返回False不抛出(self):
        notifier = EmailNotifier("smtp.test.com", 587, "a@b.com", ["c@d.com"])
        with patch.dict("os.environ", {"EMAIL_PASSWORD": "secret"}):
            with patch("smtplib.SMTP", side_effect=ConnectionRefusedError("连接拒绝")):
                result = notifier.send(self._alert())
        assert result is False


# ── Webhook 通知单元测试 ───────────────────────────────────────────────────

class TestDingTalkNotifier:

    def _alert(self):
        return PriceAlert(1, "商品A", "https://item.jd.com/1.html", 299.0, 300.0)

    def test_无URL时返回False(self):
        notifier = DingTalkNotifier(webhook_url="")
        with patch.dict("os.environ", {"WEBHOOK_URL": ""}):
            assert notifier.send(self._alert()) is False

    def test_接口返回errcode0时返回True(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"errcode": 0, "errmsg": "ok"}
        mock_resp.raise_for_status = MagicMock()

        notifier = DingTalkNotifier(webhook_url="https://fake.dingtalk.com/webhook")
        with patch("httpx.post", return_value=mock_resp):
            assert notifier.send(self._alert()) is True

    def test_接口返回错误码时返回False(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"errcode": 300001, "errmsg": "token error"}
        mock_resp.raise_for_status = MagicMock()

        notifier = DingTalkNotifier(webhook_url="https://fake.dingtalk.com/webhook")
        with patch("httpx.post", return_value=mock_resp):
            assert notifier.send(self._alert()) is False


# ── 调度任务降价通知触发逻辑 ────────────────────────────────────────────────

class TestNotificationTrigger:

    def _add_product(self, target_price=None):
        with get_session() as s:
            p = ProductRepository(s).add(
                url="https://item.jd.com/123.html",
                platform="jd",
                target_price=target_price,
            )
            return p.id

    def _mock_crawl(self, price: float):
        mock_crawler = MagicMock()
        mock_crawler.crawl.return_value = ProductInfo(price=price, name="测试商品")
        return mock_crawler

    def test_价格首次低于目标价时触发通知(self):
        pid = self._add_product(target_price=300.0)
        mock_alert_fn = MagicMock()

        with patch("scheduler.tasks.get_crawler", return_value=self._mock_crawl(299.0)):
            with patch("scheduler.tasks._send_alert", mock_alert_fn):
                run_crawl_job()

        mock_alert_fn.assert_called_once()

    def test_价格高于目标价时不触发通知(self):
        pid = self._add_product(target_price=300.0)
        mock_alert_fn = MagicMock()

        with patch("scheduler.tasks.get_crawler", return_value=self._mock_crawl(350.0)):
            with patch("scheduler.tasks._send_alert", mock_alert_fn):
                run_crawl_job()

        mock_alert_fn.assert_not_called()

    def test_价格持续低于目标价时不重复通知(self):
        """第一次抓取已低于目标价，第二次同样低于，不应重复推送"""
        pid = self._add_product(target_price=300.0)

        # 先写入一条低于目标价的历史记录
        with get_session() as s:
            PriceRepository(s).add_record(pid, price=280.0)

        mock_alert_fn = MagicMock()

        with patch("scheduler.tasks.get_crawler", return_value=self._mock_crawl(275.0)):
            with patch("scheduler.tasks._send_alert", mock_alert_fn):
                run_crawl_job()

        # 上次已经低于目标价了，不应再次通知
        mock_alert_fn.assert_not_called()

    def test_无目标价时不触发通知(self):
        pid = self._add_product(target_price=None)
        mock_alert_fn = MagicMock()

        with patch("scheduler.tasks.get_crawler", return_value=self._mock_crawl(100.0)):
            with patch("scheduler.tasks._send_alert", mock_alert_fn):
                run_crawl_job()

        mock_alert_fn.assert_not_called()
