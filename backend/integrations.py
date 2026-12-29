"""External SEO integration adapters (PageSpeed Insights, GSC, WordPress)."""

from __future__ import annotations

from typing import Any

import requests

from .config import PAGESPEED_API_KEY
from .seo_analyzer import UnsafeUrlError, validate_public_url


def test_integration_connection(provider: str, config: dict[str, Any]) -> dict[str, Any]:
    """Validate configuration and test connectivity where safe/available."""
    if provider == "pagespeed_insights":
        api_key = (config.get("api_key") or PAGESPEED_API_KEY or "").strip()
        if not api_key:
            return {
                "ok": False,
                "status": "missing_credentials",
                "message": "Provide a Google PageSpeed Insights API key to enable live Core Web Vitals checks.",
            }
        try:
            resp = requests.get(
                "https://www.googleapis.com/pagespeedonline/v5/runPagespeed",
                params={
                    "url": "https://example.com",
                    "strategy": config.get("strategy", "mobile"),
                    "key": api_key,
                },
                timeout=8,
            )
            if resp.status_code == 200:
                return {"ok": True, "status": "connected", "message": "PageSpeed Insights API key verified."}
            return {
                "ok": False,
                "status": "error",
                "message": f"PageSpeed API returned HTTP {resp.status_code}. Check key permissions.",
            }
        except requests.RequestException as exc:
            return {
                "ok": False,
                "status": "offline",
                "message": f"Unable to reach Google PageSpeed API right now: {exc}",
            }

    if provider == "google_search_console":
        site_url = (config.get("site_url") or "").strip()
        sa_email = (config.get("service_account_email") or "").strip()
        if not site_url or not sa_email:
            return {
                "ok": False,
                "status": "missing_credentials",
                "message": "Enter both verified property URL and service account email.",
            }
        return {
            "ok": True,
            "status": "configured",
            "message": f"GSC connector configured for {site_url}. Attach OAuth/service account JSON in production.",
        }

    if provider == "wordpress":
        site_url = (config.get("site_url") or "").strip()
        if not site_url:
            return {
                "ok": False,
                "status": "missing_credentials",
                "message": "Enter your WordPress site URL (e.g., https://yourdomain.com).",
            }
        try:
            safe = validate_public_url(site_url)
        except UnsafeUrlError as exc:
            return {"ok": False, "status": "invalid_url", "message": str(exc)}
        try:
            resp = requests.get(f"{safe.rstrip('/')}/wp-json/", timeout=6)
            if resp.status_code == 200:
                return {
                    "ok": True,
                    "status": "connected",
                    "message": "WordPress REST API detected and reachable.",
                }
            return {
                "ok": False,
                "status": "error",
                "message": f"WordPress REST endpoint returned HTTP {resp.status_code}.",
            }
        except requests.RequestException as exc:
            return {
                "ok": False,
                "status": "offline",
                "message": f"Could not reach WordPress REST API at {safe}: {exc}",
            }

    return {"ok": False, "status": "unknown_provider", "message": f"Unknown provider: {provider}"}
