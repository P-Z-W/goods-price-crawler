import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from dotenv import load_dotenv

from notifier.base import BaseNotifier, PriceAlert
from utils.logger import logger

load_dotenv()


class EmailNotifier(BaseNotifier):
    """SMTP 邮件通知，密码从环境变量 EMAIL_PASSWORD 读取"""

    def __init__(
        self,
        smtp_host: str,
        smtp_port: int,
        sender: str,
        recipients: list[str],
    ) -> None:
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.sender = sender
        self.recipients = recipients

    def send(self, alert: PriceAlert) -> bool:
        password = os.getenv("EMAIL_PASSWORD", "")
        if not password:
            logger.warning("[Email] EMAIL_PASSWORD 未设置，跳过邮件通知")
            return False
        if not self.recipients:
            logger.warning("[Email] 收件人列表为空，跳过邮件通知")
            return False

        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = f"降价提醒：{alert.product_name} 已降至 ¥{alert.current_price:.2f}"
            msg["From"] = self.sender
            msg["To"] = ", ".join(self.recipients)
            msg.attach(MIMEText(self._build_html(alert), "html", "utf-8"))

            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=15) as smtp:
                smtp.ehlo()
                smtp.starttls()
                smtp.login(self.sender, password)
                smtp.sendmail(self.sender, self.recipients, msg.as_string())

            logger.info(f"[Email] 通知已发送：{alert.product_name} ¥{alert.current_price:.2f}")
            return True
        except Exception as exc:
            logger.error(f"[Email] 发送失败: {exc}")
            return False

    def _build_html(self, alert: PriceAlert) -> str:
        lowest_str = f"¥{alert.lowest_price:.2f}" if alert.lowest_price else "暂无记录"
        return f"""
<html><body>
  <h2 style="color:#e44d26;">商品降价提醒</h2>
  <table cellpadding="8" style="border-collapse:collapse;">
    <tr><td><b>商品名称</b></td><td>{alert.product_name}</td></tr>
    <tr><td><b>当前价格</b></td>
        <td><span style="color:red;font-size:1.4em;font-weight:bold;">¥{alert.current_price:.2f}</span></td></tr>
    <tr><td><b>您的目标价</b></td><td>¥{alert.target_price:.2f}</td></tr>
    <tr><td><b>历史最低价</b></td><td>{lowest_str}</td></tr>
  </table>
  <p><a href="{alert.url}" style="background:#e44d26;color:white;padding:8px 16px;
     text-decoration:none;border-radius:4px;">立即查看商品</a></p>
</body></html>
"""
