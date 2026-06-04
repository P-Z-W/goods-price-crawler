from contextlib import contextmanager
from typing import Generator

from playwright.sync_api import Page, sync_playwright

from middleware.headers import random_ua


@contextmanager
def new_page(
    headless: bool = True,
    timeout_ms: int = 30_000,
) -> Generator[Page, None, None]:
    """
    提供一个配置了反自动化检测措施的 Playwright Page 上下文。
    使用方式：
        with new_page() as page:
            page.goto(url)
    headless=False 可在调试时显示浏览器窗口。
    """
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=headless,
            args=["--no-sandbox", "--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(
            user_agent=random_ua(),
            viewport={"width": 1366, "height": 768},
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
            # 禁用 WebRTC，防止真实 IP 泄露
            permissions=[],
        )
        # 覆盖 navigator.webdriver 属性，降低被识别为机器人的概率
        context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        page = context.new_page()
        page.set_default_timeout(timeout_ms)
        try:
            yield page
        finally:
            browser.close()
