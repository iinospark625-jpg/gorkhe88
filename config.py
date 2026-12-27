"""Configuration and UI-aligned constants for the GORKHE backend."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = Path(os.getenv("GORKHE_DB_PATH", str(DATA_DIR / "gorkhe.db")))
UPLOADS_DIR = BASE_DIR / "uploads"
EVIDENCE_DIR = UPLOADS_DIR / "evidence"
AVATARS_DIR = UPLOADS_DIR / "avatars"

# Upload limits matching UI ("Max 5MB")
MAX_UPLOAD_BYTES = 5 * 1024 * 1024

ALLOWED_EVIDENCE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".txt"}
ALLOWED_AVATAR_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}

# CORS origins (comma-separated env override for desktop/mobile/web deployments)
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("GORKHE_CORS_ORIGINS", "*").split(",")
    if origin.strip()
]

# Initial password for the seeded local user profile (used on first DB initialization only)
DEFAULT_USER_PASSWORD = os.getenv("GORKHE_DEFAULT_PASSWORD", "Gorkhe@12345")

# Exact UI option sets from index.html / app.js
FEED_CATEGORIES = ("All", "Phishing Links", "SMS Scams", "Financial Fraud", "Social Media")

REPORT_CATEGORIES = (
    "Phishing Link",
    "SMS Scams",
    "Financial Fraud",
    "Social Media",
    "Voice Phishing",
    "Crypto Scam",
)

PLATFORMS = ("SMS", "WhatsApp", "Facebook", "Telegram", "Email", "Website", "Viber")
MESSAGE_SOURCES = ("SMS", "WhatsApp", "Email", "Facebook", "Telegram", "Viber")
SEVERITIES = ("Low Risk", "Medium", "High", "Critical")

LANGUAGES = ("English (Nepal)", "Nepali (नेपाली)", "English (Global)")
ANONYMITY_DEFAULTS = (
    "Always prompt before public feed",
    "Always report anonymously",
    "Show verified reporter badge",
)

# Feed mapping matching app.js
REPORT_CATEGORY_TO_FEED = {
    "Phishing Link": "Phishing Links",
    "Phishing Links": "Phishing Links",
    "SMS Scams": "SMS Scams",
    "Financial Fraud": "Financial Fraud",
    "Voice Phishing": "Financial Fraud",
    "Crypto Scam": "Financial Fraud",
    "Social Media": "Social Media",
}

REPORT_CATEGORY_TO_ICON = {
    "Phishing Link": "link",
    "SMS Scams": "sms",
    "Voice Phishing": "phone",
    "Crypto Scam": "crypto",
}


def ensure_directories() -> None:
    """Create runtime data and upload directories if they do not exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    AVATARS_DIR.mkdir(parents=True, exist_ok=True)
