import aiosmtplib
from email.mime.text import MIMEText
from app.config.settings import settings


async def send_email(to_email: str, subject: str, content: str):
    if not (settings.SMTP_PASSWORD and settings.SMTP_USER):
        raise Exception("SMTP_PASSWORD or SMTP_USER is not set")

    msg = MIMEText(content, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_USER
    msg["To"] = to_email

    await aiosmtplib.send(
        msg,
        hostname=settings.SMTP_HOST,
        port=settings.SMTP_PORT,
        username=settings.SMTP_USER,
        password=settings.SMTP_PASSWORD,
        use_tls=True,           # SMTP_SSL 对应 use_tls=True
    )