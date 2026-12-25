import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "instance"


class Config:
    """Base application configuration."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "greenleaf-grocers-dev-secret-change-in-prod")
    DATABASE_PATH = Path(
        os.environ.get("DATABASE_PATH", str(DATA_DIR / "greenleaf.db"))
    )
    EXPIRY_ALERT_DAYS = int(os.environ.get("EXPIRY_ALERT_DAYS", "15"))
    SLOW_MOVING_DAYS = int(os.environ.get("SLOW_MOVING_DAYS", "30"))
    SLOW_MOVING_MAX_QTY = int(os.environ.get("SLOW_MOVING_MAX_QTY", "3"))
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB CSV upload limit
    CURRENCY_SYMBOL = os.environ.get("CURRENCY_SYMBOL", "₹")
    STORE_NAME = "GreenLeaf Grocers"
    STORE_ADDRESS = "42 Market Street, Green Valley, Bengaluru 560001"
    STORE_PHONE = "+91 80 4123 7890"
    STORE_EMAIL = "hello@greenleafgrocers.local"
    STORE_GSTIN = "29AABCG1234F1Z5"
    TESTING = False

    # Optional SMTP settings for bonus low-stock email alerts
    SMTP_HOST = os.environ.get("SMTP_HOST", "")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
    SMTP_USER = os.environ.get("SMTP_USER", "")
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    ALERT_RECIPIENT_EMAIL = os.environ.get("ALERT_RECIPIENT_EMAIL", "")


class TestConfig(Config):
    """Isolated testing configuration (caller overrides DATABASE_PATH with tmp file)."""

    TESTING = True
    SECRET_KEY = "test-secret-key"
    DATABASE_PATH = DATA_DIR / "test_greenleaf.db"
