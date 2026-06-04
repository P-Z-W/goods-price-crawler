"""
爬虫基础设施测试：中间件（retry、headers）和工具函数（helpers）。
运行：python -m pytest tests/test_crawler.py -v
"""

import time
from unittest.mock import MagicMock, patch

import pytest

from middleware.headers import random_ua, default_headers, json_headers
from middleware.retry import retry
from utils.helpers import normalize_url, detect_platform, format_price
from crawler.base import ProductInfo, CrawlerError


# ── retry 装饰器 ──────────────────────────────────────────────────────────

class TestRetryDecorator:

    def test_首次成功不重试(self):
        call_count = 0

        @retry(max_retries=3, backoff=0.01)
        def func():
            nonlocal call_count
            call_count += 1
            return "ok"

        result = func()
        assert result == "ok"
        assert call_count == 1

    def test_失败后重试直到成功(self):
        call_count = 0

        @retry(max_retries=3, backoff=0.01)
        def func():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ValueError("临时失败")
            return "success"

        result = func()
        assert result == "success"
        assert call_count == 3

    def test_超过最大重试次数后抛出最后一个异常(self):
        @retry(max_retries=2, backoff=0.01)
        def always_fail():
            raise RuntimeError("持续失败")

        with pytest.raises(RuntimeError, match="持续失败"):
            always_fail()

    def test_只捕获指定异常类型(self):
        """TypeError 不在 exceptions 列表中，应立即向外抛出不重试"""
        call_count = 0

        @retry(max_retries=3, backoff=0.01, exceptions=(ValueError,))
        def func():
            nonlocal call_count
            call_count += 1
            raise TypeError("不该重试的异常")

        with pytest.raises(TypeError):
            func()
        assert call_count == 1  # 只调用了一次，未重试

    def test_保留原函数名称(self):
        @retry(max_retries=1, backoff=0.01)
        def my_function():
            pass

        assert my_function.__name__ == "my_function"


# ── headers 中间件 ────────────────────────────────────────────────────────

class TestHeaders:

    def test_random_ua_返回非空字符串(self):
        ua = random_ua()
        assert isinstance(ua, str)
        assert len(ua) > 20

    def test_random_ua_具有随机性(self):
        # 100 次采样中应该出现不同的 UA
        uas = {random_ua() for _ in range(100)}
        assert len(uas) > 1

    def test_default_headers_包含必要字段(self):
        h = default_headers()
        assert "User-Agent" in h
        assert "Accept" in h
        assert "Accept-Language" in h

    def test_default_headers_带referer(self):
        h = default_headers(referer="https://item.jd.com/")
        assert h.get("Referer") == "https://item.jd.com/"

    def test_default_headers_不带referer时无该字段(self):
        h = default_headers()
        assert "Referer" not in h

    def test_json_headers_Accept为json(self):
        h = json_headers()
        assert "application/json" in h["Accept"]


# ── utils/helpers 工具函数 ────────────────────────────────────────────────

class TestHelpers:

    def test_normalize_url_去除fragment(self):
        url = "https://item.jd.com/100.html#comment"
        assert normalize_url(url) == "https://item.jd.com/100.html"

    def test_normalize_url_去除查询参数(self):
        url = "https://item.jd.com/100.html?utm_source=ad&ref=home"
        assert normalize_url(url) == "https://item.jd.com/100.html"

    def test_normalize_url_去除首尾空格(self):
        url = "  https://item.jd.com/100.html  "
        assert normalize_url(url) == "https://item.jd.com/100.html"

    def test_detect_platform_京东(self):
        assert detect_platform("https://item.jd.com/100.html") == "jd"
        assert detect_platform("https://www.360buy.com/product/100.html") == "jd"

    def test_detect_platform_淘宝天猫(self):
        assert detect_platform("https://item.taobao.com/item.htm?id=1") == "taobao"
        assert detect_platform("https://detail.tmall.com/item.htm?id=1") == "taobao"

    def test_detect_platform_拼多多(self):
        assert detect_platform("https://mobile.yangkeduo.com/goods.html?id=1") == "pinduoduo"

    def test_detect_platform_亚马逊(self):
        assert detect_platform("https://www.amazon.com/dp/B09") == "amazon"
        assert detect_platform("https://www.amazon.cn/dp/B09") == "amazon"

    def test_detect_platform_未知返回unknown(self):
        assert detect_platform("https://www.suning.com/product/1.html") == "unknown"

    def test_format_price_两位小数(self):
        assert format_price(2999.0) == "¥2999.00"
        assert format_price(99.9) == "¥99.90"
        assert format_price(0.5) == "¥0.50"


# ── ProductInfo 数据类 ────────────────────────────────────────────────────

class TestProductInfo:

    def test_默认值正确(self):
        info = ProductInfo()
        assert info.price is None
        assert info.name is None
        assert info.currency == "CNY"
        assert info.is_available is True

    def test_赋值后可读取(self):
        info = ProductInfo(price=1234.5, name="测试商品", currency="USD", is_available=False)
        assert info.price == 1234.5
        assert info.name == "测试商品"
        assert info.currency == "USD"
        assert info.is_available is False

    def test_CrawlerError是Exception子类(self):
        err = CrawlerError("抓取失败")
        assert isinstance(err, Exception)
        assert str(err) == "抓取失败"
