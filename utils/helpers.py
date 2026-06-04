from urllib.parse import urlparse, urlunparse

# 域名关键词 → 平台标识，按优先级排列
_PLATFORM_MAP = {
    "jd.com": "jd",
    "360buy.com": "jd",
    "taobao.com": "taobao",
    "tmall.com": "taobao",
    "pinduoduo.com": "pinduoduo",
    "yangkeduo.com": "pinduoduo",
    "amazon.cn": "amazon",
    "amazon.com": "amazon",
}


def normalize_url(url: str) -> str:
    """去除 URL 中的多余查询参数和 fragment，保留核心地址"""
    parsed = urlparse(url.strip())
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", "", ""))


def detect_platform(url: str) -> str:
    """从 URL 域名推断平台标识，未知平台返回 'unknown'"""
    host = urlparse(url).netloc.lower()
    for domain, platform in _PLATFORM_MAP.items():
        if domain in host:
            return platform
    return "unknown"


def format_price(price: float) -> str:
    """将浮点价格格式化为带两位小数的字符串"""
    return f"¥{price:.2f}"
