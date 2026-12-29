"""Automated tests for SitePulse SEO analyzer, security guards, and REST API."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import database, main
from backend.seo_analyzer import (
    SAMPLE_PAGES,
    UnsafeUrlError,
    analyze_html,
    check_robots_txt,
    generate_meta_and_schema,
    validate_public_url,
)


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Provide a FastAPI TestClient backed by an isolated temporary SQLite DB."""
    test_db = tmp_path / "test_sitepulse.db"
    monkeypatch.setattr(database, "DB_PATH", test_db)
    monkeypatch.setattr(main, "FRONTEND_DIR", Path(__file__).resolve().parent.parent / "frontend")
    database.init_db(db_path=test_db, seed=True)
    with TestClient(main.app) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# SEO Analyzer unit tests
# ---------------------------------------------------------------------------

def test_optimized_page_scores_much_higher_than_unoptimized() -> None:
    good = analyze_html(
        html=SAMPLE_PAGES["optimized"]["html"],
        url=SAMPLE_PAGES["optimized"]["url"],
        target_keyword="custom seo tool",
        source_type="sample",
    )
    bad = analyze_html(
        html=SAMPLE_PAGES["needs_work"]["html"],
        url=SAMPLE_PAGES["needs_work"]["url"],
        target_keyword="specialty coffee beans",
        source_type="sample",
    )

    assert good["scores"]["overall"] >= 85
    assert bad["scores"]["overall"] <= 55
    assert good["scores"]["overall"] > bad["scores"]["overall"] + 30
    assert good["schema"]["count"] == 1
    assert good["schema"]["types"] == ["SoftwareApplication"]
    assert good["keyword_analysis"]["in_title"] is True
    assert good["keyword_analysis"]["in_h1"] is True

    bad_codes = {i["code"] for i in bad["issues"]}
    assert "MISSING_TITLE" in bad_codes
    assert "MISSING_META_DESC" in bad_codes
    assert "MULTIPLE_H1" in bad_codes
    assert "META_NOINDEX" in bad_codes
    assert "NO_HTTPS" in bad_codes


def test_heading_hierarchy_skip_and_invalid_json_ld() -> None:
    html = """<!DOCTYPE html><html lang="en"><head>
      <meta charset="UTF-8">
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <title>Valid Test Title For SEO Analysis Check</title>
      <meta name="description" content="This is a sufficiently long meta description designed to satisfy standard search engine preview lengths comfortably without truncation.">
      <script type="application/ld+json">{ invalid json }</script>
    </head><body>
      <h1>Main Title</h1><h3>Skipped H2</h3><p>Short text.</p>
    </body></html>"""
    report = analyze_html(html=html, url="https://example.org/test")
    codes = {i["code"] for i in report["issues"]}
    assert "HEADING_SKIP" in codes
    assert "INVALID_JSON_LD" in codes


@pytest.mark.parametrize(
    "blocked_url",
    [
        "http://127.0.0.1/admin",
        "http://localhost:8000/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "ftp://example.com/file",
    ],
)
def test_ssrf_guard_blocks_unsafe_urls(blocked_url: str) -> None:
    with pytest.raises(UnsafeUrlError):
        validate_public_url(blocked_url, allow_private=False)


def test_meta_generator_and_robots_check() -> None:
    meta = generate_meta_and_schema(
        title="Example SEO Page",
        description="Fast audits and schema validation.",
        url="https://example.com/page",
        site_name="Example",
        schema_type="Article",
        author="Jane Dev",
    )
    assert "<title>Example SEO Page</title>" in meta["meta_html"]
    assert '"@type": "Article"' in meta["schema_json"]
    assert '"name": "Jane Dev"' in meta["schema_json"]

    robots = "User-agent: *\nDisallow: /wp-admin/\nAllow: /wp-admin/admin-ajax.php\nSitemap: https://example.com/sitemap.xml"
    blocked = check_robots_txt(robots, "Googlebot", "/wp-admin/edit.php")
    allowed = check_robots_txt(robots, "Googlebot", "/blog/post")
    assert blocked["allowed"] is False
    assert allowed["allowed"] is True
    assert allowed["sitemaps"] == ["https://example.com/sitemap.xml"]


# ---------------------------------------------------------------------------
# FastAPI integration tests
# ---------------------------------------------------------------------------

def test_health_dashboard_and_frontend(client: TestClient) -> None:
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["audits_stored"] >= 3

    dash = client.get("/api/v1/dashboard")
    assert dash.status_code == 200
    assert dash.json()["kpis"]["total_audits"] >= 3
    assert len(dash.json()["score_trend"]) >= 3

    index = client.get("/")
    assert index.status_code == 200
    assert "SitePulse SEO" in index.text


def test_project_audit_and_exports_flow(client: TestClient) -> None:
    proj = client.post(
        "/api/v1/projects",
        json={"name": "Acme Corp", "domain": "https://acme.example", "focus_keyword": "acme widgets"},
    )
    assert proj.status_code == 201
    project_id = proj.json()["id"]

    audit = client.post(
        "/api/v1/audits",
        json={
            "mode": "html",
            "url": "https://acme.example/widgets",
            "target_keyword": "acme widgets",
            "project_id": project_id,
            "html": SAMPLE_PAGES["optimized"]["html"],
        },
    )
    assert audit.status_code == 201
    audit_id = audit.json()["id"]
    assert audit.json()["project_id"] == project_id

    # Exports
    for fmt, expected_type in [
        ("json", "application/json"),
        ("csv", "text/csv"),
        ("html", "text/html"),
    ]:
        exp = client.get(f"/api/v1/audits/{audit_id}/export?format={fmt}")
        assert exp.status_code == 200
        assert expected_type in exp.headers["content-type"]

    # Delete project leaves audit intact
    assert client.delete(f"/api/v1/projects/{project_id}").status_code == 200
    assert client.get(f"/api/v1/audits/{audit_id}").status_code == 200


def test_keywords_crud(client: TestClient) -> None:
    created = client.post(
        "/api/v1/keywords",
        json={
            "keyword": "php seo library",
            "target_url": "https://example.com/php",
            "current_rank": 9,
            "previous_rank": 15,
            "search_volume": 600,
            "difficulty": 28,
            "intent": "commercial",
        },
    )
    assert created.status_code == 201
    kw_id = created.json()["id"]

    updated = client.patch(f"/api/v1/keywords/{kw_id}", json={"current_rank": 5})
    assert updated.status_code == 200
    assert updated.json()["current_rank"] == 5

    assert client.delete(f"/api/v1/keywords/{kw_id}").status_code == 200


def test_api_key_auth_and_wordpress_sync(client: TestClient) -> None:
    # Missing key -> 401
    unauth = client.post(
        "/api/v1/wordpress/sync",
        json={"post_id": 10, "url": "https://wp.example/hello", "html": "<h1>Hi</h1>"},
    )
    assert unauth.status_code == 401

    # Create API key
    key_resp = client.post("/api/v1/api-keys", json={"name": "WP Test"})
    assert key_resp.status_code == 201
    raw_key = key_resp.json()["api_key"]
    key_id = key_resp.json()["id"]

    # Sync with valid key
    sync = client.post(
        "/api/v1/wordpress/sync",
        headers={"X-API-Key": raw_key},
        json={
            "post_id": 42,
            "url": "https://wp.example/seo-post",
            "title": "SEO Post",
            "html": SAMPLE_PAGES["moderate"]["html"],
            "target_keyword": "custom seo tool",
        },
    )
    assert sync.status_code == 201
    assert sync.json()["post_id"] == 42
    assert sync.json()["authenticated_as"] == "WP Test"
    assert isinstance(sync.json()["overall_score"], int)

    # Revoke key -> 401 again
    assert client.delete(f"/api/v1/api-keys/{key_id}").status_code == 200
    revoked = client.post(
        "/api/v1/wordpress/sync",
        headers={"X-API-Key": raw_key},
        json={"post_id": 11, "url": "https://wp.example/hello", "html": "<h1>Hi</h1>"},
    )
    assert revoked.status_code == 401


def test_integration_secrets_are_masked_and_preserved(client: TestClient) -> None:
    save = client.put(
        "/api/v1/integrations/pagespeed_insights",
        json={"enabled": True, "config": {"api_key": "AIzaSySecretKey123456", "strategy": "desktop"}},
    )
    assert save.status_code == 200
    masked = save.json()["config"]["api_key"]
    assert "SecretKey" not in masked
    assert "*" in masked

    # Re-submit masked value -> backend preserves original secret
    resave = client.put(
        "/api/v1/integrations/pagespeed_insights",
        json={"enabled": True, "config": {"api_key": masked, "strategy": "mobile"}},
    )
    assert resave.status_code == 200
    with sqlite3.connect(database.DB_PATH) as conn:
        raw_json = conn.execute(
            "SELECT config_json FROM integrations WHERE provider = 'pagespeed_insights'"
        ).fetchone()[0]
    assert "AIzaSySecretKey123456" in raw_json
