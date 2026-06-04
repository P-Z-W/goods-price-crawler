"""
通知模块补充测试：WeComNotifier、TelegramNotifier 及 _build_notifiers 工厂。
运行：python -m pytest tests/test_notifier.py -v
"""

from unittest.mock import MagicMock, patch

import pytest

from notifier.base import PriceAlert, BaseNotifier
from notifier.webhook_notifier import WeComNotifier, TelegramNotifier
from scheduler.tasks import _build_notifiers
from storage.database import init_db


@pytest.fixture(autouse=True)
def tmp_db(tmp_path):
    init_db(str(tmp_path / "test.db"))


def _alert():
    return PriceAlert(
        product_id=1,
        product_name="测试商品",
        url="https://item.jd.com/1.html",
        current_price=199.0,
        target_price=200.0,
        lowest_price=180.0,
    )


# ── WeComNotifier ─────────────────────────────────────────────────────────

class TestWeComNotifier:

    def test_无URL时返回False(self):
        n = WeComNotifier(webhook_url="")
        with patch.dict("os.environ", {"WEBHOOK_URL": ""}):
            assert n.send(_alert()) is False

    def test_接口成功返回True(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"errcode": 0, "errmsg": "ok"}
        mock_resp.raise_for_status = MagicMock()

        n = WeComNotifier(webhook_url="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=fake")
        with patch("httpx.post", return_value=mock_resp):
            assert n.send(_alert()) is True

    def test_接口失败返回False(self):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {"errcode": 93000, "errmsg": "invalid webhook url"}
        mock_resp.raise_for_status = MagicMock()

        n = WeComNotifier(webhook_url="https://fake.url")
        with patch("httpx.post", return_value=mock_resp):
            assert n.send(_alert()) is False

    def test_网络异常返回False不抛出(self):
        import httpx
        n = WeComNotifier(webhook_url="https://fake.url")
        with patch("httpx.post", side_effect=httpx.ConnectTimeout("超时")):
            assert n.send(_alert()) is False


# ── TelegramNotifier ──────────────────────────────────────────────────────

class TestTelegramNotifier:

    def test_未配置token时返回False(self):
        with patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "", "TELEGRAM_CHAT_ID": "123"}):
            n = TelegramNotifier()
            assert n.send(_alert()) is False

    def test_未配置chat_id时返回False(self):
        with patch.dict("os.environ", {"TELEGRAM_BOT_TOKEN": "fake_token", "TELEGRAM_CHAT_ID": ""}):
            n = TelegramNotifier()
            assert n.send(_alert()) is False

    def test_发送成功返回True(self):
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()

        env = {"TELEGRAM_BOT_TOKEN": "123:ABC", "TELEGRAM_CHAT_ID": "-100123456"}
        with patch.dict("os.environ", env):
            n = TelegramNotifier()
            with patch("httpx.post", return_value=mock_resp):
                assert n.send(_alert()) is True

    def test_网络异常返回False不抛出(self):
        import httpx
        env = {"TELEGRAM_BOT_TOKEN": "123:ABC", "TELEGRAM_CHAT_ID": "-100123456"}
        with patch.dict("os.environ", env):
            n = TelegramNotifier()
            with patch("httpx.post", side_effect=httpx.ConnectError("断开")):
                assert n.send(_alert()) is False


# ── _build_notifiers 工厂 ─────────────────────────────────────────────────

class TestBuildNotifiers:

    def _patch_settings(self, email_enabled=False, webhook_enabled=False, webhook_type="dingtalk"):
        from config.loader import Settings, EmailConfig, WebhookConfig, NotifierConfig
        mock_cfg = MagicMock()
        mock_cfg.notifier.email.enabled = email_enabled
        mock_cfg.notifier.webhook.enabled = webhook_enabled
        mock_cfg.notifier.webhook.type = webhook_type
        mock_cfg.notifier.email.smtp_host = "smtp.test.com"
        mock_cfg.notifier.email.smtp_port = 587
        mock_cfg.notifier.email.sender = "a@b.com"
        mock_cfg.notifier.email.recipients = ["c@d.com"]
        return mock_cfg

    def test_全部关闭时返回空列表(self):
        with patch("config.loader.get_settings", return_value=self._patch_settings()):
            notifiers = _build_notifiers()
        assert notifiers == []

    def test_邮件开启时包含EmailNotifier(self):
        from notifier.email_notifier import EmailNotifier
        with patch("config.loader.get_settings", return_value=self._patch_settings(email_enabled=True)):
            notifiers = _build_notifiers()
        assert any(isinstance(n, EmailNotifier) for n in notifiers)

    def test_dingtalk开启时包含DingTalkNotifier(self):
        from notifier.webhook_notifier import DingTalkNotifier
        cfg = self._patch_settings(webhook_enabled=True, webhook_type="dingtalk")
        with patch("config.loader.get_settings", return_value=cfg):
            notifiers = _build_notifiers()
        assert any(isinstance(n, DingTalkNotifier) for n in notifiers)

    def test_wecom开启时包含WeComNotifier(self):
        cfg = self._patch_settings(webhook_enabled=True, webhook_type="wecom")
        with patch("config.loader.get_settings", return_value=cfg):
            notifiers = _build_notifiers()
        assert any(isinstance(n, WeComNotifier) for n in notifiers)

    def test_telegram开启时包含TelegramNotifier(self):
        cfg = self._patch_settings(webhook_enabled=True, webhook_type="telegram")
        with patch("config.loader.get_settings", return_value=cfg):
            notifiers = _build_notifiers()
        assert any(isinstance(n, TelegramNotifier) for n in notifiers)

    def test_邮件和webhook同时开启时返回两个(self):
        cfg = self._patch_settings(email_enabled=True, webhook_enabled=True)
        with patch("config.loader.get_settings", return_value=cfg):
            notifiers = _build_notifiers()
        assert len(notifiers) == 2


# ── PriceAlert 数据类 ─────────────────────────────────────────────────────

class TestPriceAlert:

    def test_必填字段(self):
        a = PriceAlert(
            product_id=42,
            product_name="商品A",
            url="https://item.jd.com/42.html",
            current_price=299.0,
            target_price=300.0,
        )
        assert a.product_id == 42
        assert a.lowest_price is None  # 可选字段默认为 None

    def test_BaseNotifier是抽象类无法直接实例化(self):
        with pytest.raises(TypeError):
            BaseNotifier()
