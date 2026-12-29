"""Centralized configuration for SitePulse SEO."""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_DIR = BASE_DIR / "data"
DB_PATH = Path(os.getenv("SITEPULSE_DB_PATH", str(DATA_DIR / "sitepulse.db")))

APP_NAME = "SitePulse SEO"
APP_VERSION = "1.0.0"
API_PREFIX = "/api/v1"

# Fetch safety limits for live URL auditing
FETCH_TIMEOUT_SECONDS = int(os.getenv("SITEPULSE_FETCH_TIMEOUT", "12"))
FETCH_MAX_BYTES = int(os.getenv("SITEPULSE_FETCH_MAX_BYTES", str(3 * 1024 * 1024)))
ALLOW_PRIVATE_URLS = os.getenv("SITEPULSE_ALLOW_PRIVATE_URLS", "false").lower() == "true"
USER_AGENT = os.getenv(
    "SITEPULSE_USER_AGENT",
    f"SitePulseSEO/{APP_VERSION} (+https://example.local/sitepulse-bot)",
)

# Optional CORS origins (comma-separated)
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv("SITEPULSE_CORS_ORIGINS", "*").split(",")
    if origin.strip()
]

# Optional external integration defaults
PAGESPEED_API_KEY = os.getenv("GOOGLE_PAGESPEED_API_KEY", "")
