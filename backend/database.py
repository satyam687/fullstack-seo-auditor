"""SQLite database layer with schema migration, helpers, and demo seeding."""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import DB_PATH


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Return (raw_key, key_prefix, key_hash)."""
    raw = f"sp_{secrets.token_urlsafe(24)}"
    return raw, raw[:10], hash_api_key(raw)


def mask_secret(value: str | None) -> str:
    if not value:
        return ""
    if len(value) <= 6:
        return "*" * len(value)
    return f"{value[:3]}{'*' * min(10, len(value) - 5)}{value[-2:]}"


@contextmanager
def get_conn(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    domain TEXT NOT NULL,
    focus_keyword TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NULL REFERENCES projects(id) ON DELETE SET NULL,
    url TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK(source_type IN ('url', 'html', 'sample', 'wordpress')),
    target_keyword TEXT NOT NULL DEFAULT '',
    page_title TEXT NOT NULL DEFAULT '',
    overall_score INTEGER NOT NULL,
    on_page_score INTEGER NOT NULL,
    technical_score INTEGER NOT NULL,
    content_score INTEGER NOT NULL,
    social_schema_score INTEGER NOT NULL,
    performance_score INTEGER NOT NULL,
    critical_count INTEGER NOT NULL DEFAULT 0,
    warning_count INTEGER NOT NULL DEFAULT 0,
    passed_count INTEGER NOT NULL DEFAULT 0,
    metrics_json TEXT NOT NULL,
    report_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    audit_id INTEGER NOT NULL REFERENCES audits(id) ON DELETE CASCADE,
    severity TEXT NOT NULL CHECK(severity IN ('critical', 'warning', 'info', 'passed')),
    category TEXT NOT NULL,
    code TEXT NOT NULL,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    recommendation TEXT NOT NULL DEFAULT '',
    snippet TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS keywords (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NULL REFERENCES projects(id) ON DELETE SET NULL,
    keyword TEXT NOT NULL,
    target_url TEXT NOT NULL DEFAULT '',
    current_rank INTEGER NULL,
    previous_rank INTEGER NULL,
    search_volume INTEGER NOT NULL DEFAULT 0,
    difficulty INTEGER NOT NULL DEFAULT 0,
    intent TEXT NOT NULL DEFAULT 'informational',
    updated_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS integrations (
    provider TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0,
    config_json TEXT NOT NULL DEFAULT '{}',
    last_status TEXT NOT NULL DEFAULT 'not_configured',
    last_checked_at TEXT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS api_keys (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    key_prefix TEXT NOT NULL,
    key_hash TEXT NOT NULL UNIQUE,
    scopes TEXT NOT NULL DEFAULT 'audit:write,wordpress:sync,read',
    last_used_at TEXT NULL,
    created_at TEXT NOT NULL
);
"""


def init_db(db_path: Path | None = None, seed: bool = True) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        _ensure_default_integrations(conn)
        if seed:
            _seed_demo_data_if_empty(conn)


def _ensure_default_integrations(conn: sqlite3.Connection) -> None:
    now = utc_now_iso()
    defaults = [
        (
            "google_search_console",
            "Google Search Console",
            json.dumps({"site_url": "", "service_account_email": "", "api_key": ""}),
        ),
        (
            "pagespeed_insights",
            "Google PageSpeed Insights",
            json.dumps({"api_key": "", "strategy": "mobile"}),
        ),
        (
            "wordpress",
            "WordPress REST Connector",
            json.dumps({"site_url": "", "username": "", "app_password": "", "auto_sync": True}),
        ),
    ]
    for provider, display_name, config_json in defaults:
        conn.execute(
            """
            INSERT OR IGNORE INTO integrations
                (provider, display_name, enabled, config_json, last_status, updated_at)
            VALUES (?, ?, 0, ?, 'not_configured', ?)
            """,
            (provider, display_name, config_json, now),
        )


def _seed_demo_data_if_empty(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
    if count > 0:
        return

    from .seo_analyzer import SAMPLE_PAGES, analyze_html  # local import avoids cycles

    now = datetime.now(timezone.utc).replace(microsecond=0)

    def ts(days_ago: int) -> str:
        return (now - timedelta(days=days_ago)).isoformat()

    p1 = conn.execute(
        """
        INSERT INTO projects (name, domain, focus_keyword, notes, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "Northstar Web Studio",
            "https://northstarstudio.example",
            "custom seo tool",
            "Agency flagship website tracked for technical & on-page SEO.",
            ts(14),
            ts(1),
        ),
    ).lastrowid

    p2 = conn.execute(
        """
        INSERT INTO projects (name, domain, focus_keyword, notes, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            "Harbor Coffee Roasters",
            "https://harborcoffee.example",
            "specialty coffee beans",
            "WooCommerce storefront synced via WordPress plugin.",
            ts(10),
            ts(2),
        ),
    ).lastrowid

    seeded_audits = [
        (p2, "https://harborcoffee.example/shop", "sample", "specialty coffee beans", SAMPLE_PAGES["needs_work"]["html"], ts(9)),
        (p1, "https://northstarstudio.example/seo-guide", "sample", "custom seo tool", SAMPLE_PAGES["moderate"]["html"], ts(5)),
        (p1, "https://northstarstudio.example/", "sample", "custom seo tool", SAMPLE_PAGES["optimized"]["html"], ts(1)),
    ]

    for project_id, url, source_type, kw, html, created_at in seeded_audits:
        report = analyze_html(html=html, url=url, target_keyword=kw, source_type=source_type)
        insert_audit(conn, report, project_id=project_id, created_at=created_at)

    demo_keywords = [
        (p1, "custom seo tool", "https://northstarstudio.example/", 4, 8, 2400, 42, "commercial"),
        (p1, "technical seo audit checklist", "https://northstarstudio.example/seo-guide", 7, 11, 1900, 38, "informational"),
        (p1, "wordpress seo api integration", "https://northstarstudio.example/integrations", 12, 15, 720, 31, "commercial"),
        (p2, "specialty coffee beans", "https://harborcoffee.example/shop", 14, 19, 8100, 64, "transactional"),
        (p2, "single origin espresso roast", "https://harborcoffee.example/espresso", 6, 9, 1300, 44, "transactional"),
    ]
    for project_id, kw, url, rank, prev, vol, diff, intent in demo_keywords:
        conn.execute(
            """
            INSERT INTO keywords
                (project_id, keyword, target_url, current_rank, previous_rank,
                 search_volume, difficulty, intent, updated_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (project_id, kw, url, rank, prev, vol, diff, intent, ts(1), ts(10)),
        )


def insert_audit(
    conn: sqlite3.Connection,
    report: dict[str, Any],
    project_id: int | None = None,
    created_at: str | None = None,
) -> int:
    ts = created_at or utc_now_iso()
    scores = report["scores"]
    counts = report["issue_counts"]
    meta = report["meta"]
    cur = conn.execute(
        """
        INSERT INTO audits (
            project_id, url, source_type, target_keyword, page_title,
            overall_score, on_page_score, technical_score, content_score,
            social_schema_score, performance_score,
            critical_count, warning_count, passed_count,
            metrics_json, report_json, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            project_id,
            report["url"],
            report["source_type"],
            report.get("target_keyword", ""),
            meta.get("title", "") or "(No title)",
            scores["overall"],
            scores["on_page"],
            scores["technical"],
            scores["content"],
            scores["social_schema"],
            scores["performance"],
            counts["critical"],
            counts["warning"],
            counts["passed"],
            json.dumps(report["metrics"]),
            json.dumps(report),
            ts,
        ),
    )
    audit_id = int(cur.lastrowid)
    for issue in report["issues"]:
        conn.execute(
            """
            INSERT INTO audit_issues
                (audit_id, severity, category, code, title, message, recommendation, snippet)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                audit_id,
                issue["severity"],
                issue["category"],
                issue["code"],
                issue["title"],
                issue["message"],
                issue.get("recommendation", ""),
                issue.get("snippet", ""),
            ),
        )
    return audit_id


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None
