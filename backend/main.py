"""FastAPI backend for SitePulse SEO — Full-Stack Custom SEO Tool."""

from __future__ import annotations

import csv
import html as html_lib
import io
import json
from contextlib import asynccontextmanager
from typing import Any, Literal

import requests
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import API_PREFIX, APP_NAME, APP_VERSION, CORS_ORIGINS, FRONTEND_DIR
from .database import (
    generate_api_key,
    get_conn,
    hash_api_key,
    init_db,
    insert_audit,
    mask_secret,
    row_to_dict,
    utc_now_iso,
)
from .integrations import test_integration_connection
from .seo_analyzer import (
    SAMPLE_PAGES,
    UnsafeUrlError,
    analyze_html,
    check_robots_txt,
    fetch_url_data,
    generate_meta_and_schema,
)


# ---------------------------------------------------------------------------
# Lifespan & App setup
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db(seed=True)
    yield


app = FastAPI(
    title=APP_NAME,
    version=APP_VERSION,
    description=(
        "Full-stack custom SEO auditing, keyword tracking, structured data validation, "
        "and WordPress/PHP API integration platform."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------

class ProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    domain: str = Field(..., min_length=3, max_length=255)
    focus_keyword: str = Field("", max_length=120)
    notes: str = Field("", max_length=1000)


class ProjectUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=120)
    domain: str | None = Field(None, min_length=3, max_length=255)
    focus_keyword: str | None = Field(None, max_length=120)
    notes: str | None = Field(None, max_length=1000)


class AuditRequest(BaseModel):
    mode: Literal["url", "html", "sample"] = "url"
    url: str = Field("", max_length=500)
    html: str = Field("", max_length=2_000_000)
    sample_key: Literal["optimized", "moderate", "needs_work"] = "optimized"
    target_keyword: str = Field("", max_length=120)
    project_id: int | None = None


class KeywordCreate(BaseModel):
    project_id: int | None = None
    keyword: str = Field(..., min_length=1, max_length=150)
    target_url: str = Field("", max_length=500)
    current_rank: int | None = Field(None, ge=1, le=200)
    previous_rank: int | None = Field(None, ge=1, le=200)
    search_volume: int = Field(0, ge=0, le=10_000_000)
    difficulty: int = Field(0, ge=0, le=100)
    intent: Literal["informational", "commercial", "transactional", "navigational"] = "informational"


class KeywordUpdate(BaseModel):
    project_id: int | None = None
    keyword: str | None = Field(None, min_length=1, max_length=150)
    target_url: str | None = Field(None, max_length=500)
    current_rank: int | None = Field(None, ge=1, le=200)
    previous_rank: int | None = Field(None, ge=1, le=200)
    search_volume: int | None = Field(None, ge=0, le=10_000_000)
    difficulty: int | None = Field(None, ge=0, le=100)
    intent: Literal["informational", "commercial", "transactional", "navigational"] | None = None


class IntegrationUpdate(BaseModel):
    enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict)


class ApiKeyCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    scopes: str = Field("audit:write,wordpress:sync,read", max_length=200)


class MetaGeneratorRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field("", max_length=400)
    url: str = Field("https://example.com/", max_length=500)
    image_url: str = Field("", max_length=500)
    site_name: str = Field("", max_length=120)
    schema_type: str = Field("WebPage", max_length=60)
    author: str = Field("", max_length=120)
    canonical: str = Field("", max_length=500)
    robots: str = Field("index, follow", max_length=80)


class RobotsCheckRequest(BaseModel):
    robots_content: str = Field("", max_length=100_000)
    user_agent: str = Field("Googlebot", max_length=80)
    path: str = Field("/", max_length=500)


class WordPressSyncRequest(BaseModel):
    post_id: int = Field(..., ge=1)
    url: str = Field(..., min_length=3, max_length=500)
    title: str = Field("", max_length=300)
    html: str = Field(..., min_length=1, max_length=2_000_000)
    target_keyword: str = Field("", max_length=120)
    project_id: int | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SENSITIVE_KEYS = {"api_key", "app_password", "secret", "token", "client_secret"}


def _mask_config(config: dict[str, Any]) -> dict[str, Any]:
    masked: dict[str, Any] = {}
    for k, v in config.items():
        if k.lower() in SENSITIVE_KEYS and isinstance(v, str) and v:
            masked[k] = mask_secret(v)
        else:
            masked[k] = v
    return masked


def verify_api_key(x_api_key: str | None = Header(default=None, alias="X-API-Key")) -> dict[str, Any]:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Missing X-API-Key header.")
    key_hash = hash_api_key(x_api_key.strip())
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, name, key_prefix, scopes FROM api_keys WHERE key_hash = ?",
            (key_hash,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=401, detail="Invalid API key.")
        conn.execute(
            "UPDATE api_keys SET last_used_at = ? WHERE id = ?",
            (utc_now_iso(), row["id"]),
        )
        return dict(row)


def _format_audit_summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "url": row["url"],
        "source_type": row["source_type"],
        "target_keyword": row["target_keyword"],
        "page_title": row["page_title"],
        "overall_score": row["overall_score"],
        "scores": {
            "overall": row["overall_score"],
            "on_page": row["on_page_score"],
            "technical": row["technical_score"],
            "content": row["content_score"],
            "social_schema": row["social_schema_score"],
            "performance": row["performance_score"],
        },
        "issue_counts": {
            "critical": row["critical_count"],
            "warning": row["warning_count"],
            "passed": row["passed_count"],
        },
        "created_at": row["created_at"],
    }


def _render_html_report(report: dict[str, Any], audit_id: int, created_at: str) -> str:
    esc = html_lib.escape
    scores = report["scores"]
    rows_html = []
    for issue in report["issues"]:
        badge_color = {
            "critical": "#dc2626",
            "warning": "#d97706",
            "info": "#2563eb",
            "passed": "#059669",
        }.get(issue["severity"], "#475569")
        snippet_block = (
            f'<pre style="background:#0f172a;color:#e2e8f0;padding:8px 10px;border-radius:6px;font-size:12px;overflow:auto">{esc(issue["snippet"])}</pre>'
            if issue.get("snippet")
            else ""
        )
        rows_html.append(
            f"""
            <tr>
              <td style="padding:10px;border-bottom:1px solid #e2e8f0;vertical-align:top">
                <span style="display:inline-block;padding:2px 8px;border-radius:999px;background:{badge_color};color:#fff;font-size:11px;text-transform:uppercase">{esc(issue["severity"])}</span>
              </td>
              <td style="padding:10px;border-bottom:1px solid #e2e8f0;vertical-align:top">{esc(issue["category"].replace("_", " ").title())}</td>
              <td style="padding:10px;border-bottom:1px solid #e2e8f0">
                <strong>{esc(issue["title"])}</strong><br>
                <span style="color:#475569">{esc(issue["message"])}</span>
                {f'<div style="margin-top:4px;color:#0f766e"><strong>Fix:</strong> {esc(issue["recommendation"])}</div>' if issue.get("recommendation") else ""}
                {snippet_block}
              </td>
            </tr>"""
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>SitePulse SEO Report #{audit_id} — {esc(report["url"])}</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 0; padding: 32px; background: #f8fafc; color: #0f172a; }}
    .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 24px; max-width: 980px; margin: 0 auto 20px; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 12px; margin-top: 16px; }}
    .stat {{ background: #f1f5f9; border-radius: 8px; padding: 12px; text-align: center; }}
    .stat strong {{ display: block; font-size: 26px; color: #0f172a; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  </style>
</head>
<body>
  <div class="card">
    <h1 style="margin:0 0 6px">SitePulse SEO Audit Report #{audit_id}</h1>
    <p style="margin:0;color:#475569"><strong>URL:</strong> {esc(report["url"])} &nbsp;|&nbsp; <strong>Keyword:</strong> {esc(report.get("target_keyword") or "—")} &nbsp;|&nbsp; <strong>Date:</strong> {esc(created_at)}</p>
    <div class="grid">
      <div class="stat"><strong>{scores["overall"]}</strong>Overall</div>
      <div class="stat"><strong>{scores["on_page"]}</strong>On-Page</div>
      <div class="stat"><strong>{scores["technical"]}</strong>Technical</div>
      <div class="stat"><strong>{scores["content"]}</strong>Content</div>
      <div class="stat"><strong>{scores["social_schema"]}</strong>Social/Schema</div>
      <div class="stat"><strong>{scores["performance"]}</strong>Performance</div>
    </div>
  </div>
  <div class="card">
    <h2 style="margin-top:0">Findings ({len(report["issues"])})</h2>
    <table>
      <thead>
        <tr>
          <th style="text-align:left;padding:10px;border-bottom:2px solid #cbd5e1">Severity</th>
          <th style="text-align:left;padding:10px;border-bottom:2px solid #cbd5e1">Category</th>
          <th style="text-align:left;padding:10px;border-bottom:2px solid #cbd5e1">Details</th>
        </tr>
      </thead>
      <tbody>{''.join(rows_html)}</tbody>
    </table>
  </div>
</body>
</html>"""


# ---------------------------------------------------------------------------
# API Routes: Health & Dashboard
# ---------------------------------------------------------------------------

@app.get(f"{API_PREFIX}/health", tags=["System"])
def health() -> dict[str, Any]:
    with get_conn() as conn:
        audit_count = conn.execute("SELECT COUNT(*) FROM audits").fetchone()[0]
    return {
        "status": "ok",
        "app": APP_NAME,
        "version": APP_VERSION,
        "audits_stored": audit_count,
        "timestamp": utc_now_iso(),
    }


@app.get(f"{API_PREFIX}/samples", tags=["Audits"])
def list_samples() -> list[dict[str, str]]:
    return [
        {"key": key, "label": val["label"], "url": val["url"], "keyword": val["keyword"]}
        for key, val in SAMPLE_PAGES.items()
    ]


@app.get(f"{API_PREFIX}/dashboard", tags=["Dashboard"])
def get_dashboard() -> dict[str, Any]:
    with get_conn() as conn:
        totals = conn.execute(
            """
            SELECT
              COUNT(*) AS total_audits,
              COALESCE(ROUND(AVG(overall_score), 1), 0) AS avg_score,
              COALESCE(SUM(critical_count), 0) AS total_critical,
              COALESCE(SUM(warning_count), 0) AS total_warnings,
              COALESCE(SUM(passed_count), 0) AS total_passed
            FROM audits
            """
        ).fetchone()
        project_count = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
        keyword_count = conn.execute("SELECT COUNT(*) FROM keywords").fetchone()[0]
        recent_rows = conn.execute(
            "SELECT * FROM audits ORDER BY created_at DESC, id DESC LIMIT 10"
        ).fetchall()
        trend_rows = conn.execute(
            "SELECT id, url, overall_score, created_at FROM audits ORDER BY created_at ASC, id ASC LIMIT 12"
        ).fetchall()
        top_issues_rows = conn.execute(
            """
            SELECT code, title, severity, category, COUNT(*) AS occurrences
            FROM audit_issues
            WHERE severity IN ('critical', 'warning')
            GROUP BY code, title, severity, category
            ORDER BY CASE severity WHEN 'critical' THEN 0 ELSE 1 END, occurrences DESC
            LIMIT 6
            """
        ).fetchall()

    return {
        "kpis": {
            "total_audits": totals["total_audits"],
            "avg_score": totals["avg_score"],
            "total_critical": totals["total_critical"],
            "total_warnings": totals["total_warnings"],
            "total_passed": totals["total_passed"],
            "project_count": project_count,
            "keyword_count": keyword_count,
        },
        "score_trend": [dict(r) for r in trend_rows],
        "recent_audits": [_format_audit_summary(dict(r)) for r in recent_rows],
        "top_issues": [dict(r) for r in top_issues_rows],
    }


# ---------------------------------------------------------------------------
# API Routes: Audits
# ---------------------------------------------------------------------------

@app.post(f"{API_PREFIX}/audits", status_code=201, tags=["Audits"])
def create_audit(payload: AuditRequest) -> dict[str, Any]:
    http_meta: dict[str, Any] = {}
    if payload.mode == "sample":
        sample = SAMPLE_PAGES.get(payload.sample_key)
        if not sample:
            raise HTTPException(status_code=400, detail="Unknown sample key.")
        html = sample["html"]
        url = payload.url.strip() or sample["url"]
        target_kw = payload.target_keyword.strip() or sample["keyword"]
        source_type = "sample"
    elif payload.mode == "html":
        if not payload.html.strip():
            raise HTTPException(status_code=400, detail="HTML content cannot be empty.")
        html = payload.html
        url = payload.url.strip() or "https://example.com/"
        target_kw = payload.target_keyword.strip()
        source_type = "html"
    else:
        if not payload.url.strip():
            raise HTTPException(status_code=400, detail="URL is required for live audit mode.")
        try:
            fetched = fetch_url_data(payload.url)
        except UnsafeUrlError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except requests.RequestException as exc:
            raise HTTPException(
                status_code=502,
                detail=f"Failed to fetch live URL: {exc}. Try 'Paste HTML' or 'Load Sample' if offline.",
            ) from exc
        html = fetched["html"]
        url = fetched["url"]
        target_kw = payload.target_keyword.strip()
        source_type = "url"
        http_meta = {
            "status_code": fetched["status_code"],
            "response_time_ms": fetched["response_time_ms"],
            "headers": fetched["headers"],
            "robots": fetched["robots"],
        }

    report = analyze_html(
        html=html,
        url=url,
        target_keyword=target_kw,
        source_type=source_type,
        http_meta=http_meta,
    )

    with get_conn() as conn:
        if payload.project_id is not None:
            proj = conn.execute("SELECT id FROM projects WHERE id = ?", (payload.project_id,)).fetchone()
            if not proj:
                raise HTTPException(status_code=404, detail="Project not found.")
        audit_id = insert_audit(conn, report, project_id=payload.project_id)
        row = conn.execute("SELECT created_at FROM audits WHERE id = ?", (audit_id,)).fetchone()

    return {
        "id": audit_id,
        "project_id": payload.project_id,
        "created_at": row["created_at"],
        "report": report,
    }


@app.get(f"{API_PREFIX}/audits", tags=["Audits"])
def list_audits(
    project_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if project_id is not None:
            rows = conn.execute(
                "SELECT * FROM audits WHERE project_id = ? ORDER BY created_at DESC, id DESC LIMIT ?",
                (project_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM audits ORDER BY created_at DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [_format_audit_summary(dict(r)) for r in rows]


@app.get(f"{API_PREFIX}/audits/{{audit_id}}", tags=["Audits"])
def get_audit(audit_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM audits WHERE id = ?", (audit_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Audit not found.")
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "created_at": row["created_at"],
        "report": json.loads(row["report_json"]),
    }


@app.delete(f"{API_PREFIX}/audits/{{audit_id}}", tags=["Audits"])
def delete_audit(audit_id: int) -> dict[str, bool]:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM audits WHERE id = ?", (audit_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Audit not found.")
    return {"deleted": True}


@app.get(f"{API_PREFIX}/audits/{{audit_id}}/export", tags=["Audits"])
def export_audit(
    audit_id: int,
    format: Literal["json", "csv", "html"] = Query(default="json"),
) -> Response:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM audits WHERE id = ?", (audit_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Audit not found.")
    report = json.loads(row["report_json"])

    if format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Severity", "Category", "Code", "Title", "Message", "Recommendation"])
        for issue in report["issues"]:
            writer.writerow([
                issue["severity"],
                issue["category"],
                issue["code"],
                issue["title"],
                issue["message"],
                issue.get("recommendation", ""),
            ])
        return PlainTextResponse(
            content=buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="sitepulse-audit-{audit_id}.csv"'},
        )

    if format == "html":
        html_doc = _render_html_report(report, audit_id, row["created_at"])
        return HTMLResponse(
            content=html_doc,
            headers={"Content-Disposition": f'attachment; filename="sitepulse-audit-{audit_id}.html"'},
        )

    return Response(
        content=json.dumps({"id": audit_id, "created_at": row["created_at"], "report": report}, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="sitepulse-audit-{audit_id}.json"'},
    )


# ---------------------------------------------------------------------------
# API Routes: Projects
# ---------------------------------------------------------------------------

@app.get(f"{API_PREFIX}/projects", tags=["Projects"])
def list_projects() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT p.*,
              (SELECT COUNT(*) FROM audits a WHERE a.project_id = p.id) AS audit_count,
              (SELECT a.overall_score FROM audits a WHERE a.project_id = p.id ORDER BY a.created_at DESC, a.id DESC LIMIT 1) AS latest_score,
              (SELECT COUNT(*) FROM keywords k WHERE k.project_id = p.id) AS keyword_count
            FROM projects p
            ORDER BY p.updated_at DESC, p.id DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


@app.post(f"{API_PREFIX}/projects", status_code=201, tags=["Projects"])
def create_project(payload: ProjectCreate) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO projects (name, domain, focus_keyword, notes, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (payload.name.strip(), payload.domain.strip(), payload.focus_keyword.strip(), payload.notes.strip(), now, now),
        )
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


@app.get(f"{API_PREFIX}/projects/{{project_id}}", tags=["Projects"])
def get_project(project_id: int) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Project not found.")
    return dict(row)


@app.patch(f"{API_PREFIX}/projects/{{project_id}}", tags=["Projects"])
def update_project(project_id: int, payload: ProjectUpdate) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return get_project(project_id)
    updates["updated_at"] = utc_now_iso()
    cols = ", ".join(f"{k} = ?" for k in updates)
    with get_conn() as conn:
        cur = conn.execute(f"UPDATE projects SET {cols} WHERE id = ?", (*updates.values(), project_id))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Project not found.")
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return dict(row)


@app.delete(f"{API_PREFIX}/projects/{{project_id}}", tags=["Projects"])
def delete_project(project_id: int) -> dict[str, bool]:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"deleted": True}


# ---------------------------------------------------------------------------
# API Routes: Keywords
# ---------------------------------------------------------------------------

@app.get(f"{API_PREFIX}/keywords", tags=["Keywords"])
def list_keywords(project_id: int | None = Query(default=None)) -> list[dict[str, Any]]:
    with get_conn() as conn:
        if project_id is not None:
            rows = conn.execute(
                """
                SELECT k.*, p.name AS project_name
                FROM keywords k LEFT JOIN projects p ON p.id = k.project_id
                WHERE k.project_id = ?
                ORDER BY COALESCE(k.current_rank, 999) ASC, k.search_volume DESC
                """,
                (project_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT k.*, p.name AS project_name
                FROM keywords k LEFT JOIN projects p ON p.id = k.project_id
                ORDER BY COALESCE(k.current_rank, 999) ASC, k.search_volume DESC
                """
            ).fetchall()
    return [dict(r) for r in rows]


@app.post(f"{API_PREFIX}/keywords", status_code=201, tags=["Keywords"])
def create_keyword(payload: KeywordCreate) -> dict[str, Any]:
    now = utc_now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO keywords
                (project_id, keyword, target_url, current_rank, previous_rank,
                 search_volume, difficulty, intent, updated_at, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.project_id,
                payload.keyword.strip(),
                payload.target_url.strip(),
                payload.current_rank,
                payload.previous_rank,
                payload.search_volume,
                payload.difficulty,
                payload.intent,
                now,
                now,
            ),
        )
        row = conn.execute("SELECT * FROM keywords WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


@app.patch(f"{API_PREFIX}/keywords/{{keyword_id}}", tags=["Keywords"])
def update_keyword(keyword_id: int, payload: KeywordUpdate) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        with get_conn() as conn:
            row = row_to_dict(conn.execute("SELECT * FROM keywords WHERE id = ?", (keyword_id,)).fetchone())
        if not row:
            raise HTTPException(status_code=404, detail="Keyword not found.")
        return row
    updates["updated_at"] = utc_now_iso()
    cols = ", ".join(f"{k} = ?" for k in updates)
    with get_conn() as conn:
        cur = conn.execute(f"UPDATE keywords SET {cols} WHERE id = ?", (*updates.values(), keyword_id))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Keyword not found.")
        row = conn.execute("SELECT * FROM keywords WHERE id = ?", (keyword_id,)).fetchone()
    return dict(row)


@app.delete(f"{API_PREFIX}/keywords/{{keyword_id}}", tags=["Keywords"])
def delete_keyword(keyword_id: int) -> dict[str, bool]:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM keywords WHERE id = ?", (keyword_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="Keyword not found.")
    return {"deleted": True}


# ---------------------------------------------------------------------------
# API Routes: Integrations & API Keys
# ---------------------------------------------------------------------------

@app.get(f"{API_PREFIX}/integrations", tags=["Integrations"])
def list_integrations() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM integrations ORDER BY provider ASC").fetchall()
    result = []
    for r in rows:
        item = dict(r)
        raw_cfg = json.loads(item.pop("config_json") or "{}")
        item["enabled"] = bool(item["enabled"])
        item["config"] = _mask_config(raw_cfg)
        result.append(item)
    return result


@app.put(f"{API_PREFIX}/integrations/{{provider}}", tags=["Integrations"])
def update_integration(provider: str, payload: IntegrationUpdate) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM integrations WHERE provider = ?", (provider,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Integration provider not found.")
        existing_cfg = json.loads(row["config_json"] or "{}")
        merged = dict(existing_cfg)
        for k, v in payload.config.items():
            # Preserve existing secret if user submits masked placeholder unchanged
            if k.lower() in SENSITIVE_KEYS and isinstance(v, str) and "*" in v:
                continue
            merged[k] = v
        conn.execute(
            """
            UPDATE integrations
            SET enabled = ?, config_json = ?, last_status = 'configured', updated_at = ?
            WHERE provider = ?
            """,
            (1 if payload.enabled else 0, json.dumps(merged), utc_now_iso(), provider),
        )
        updated = conn.execute("SELECT * FROM integrations WHERE provider = ?", (provider,)).fetchone()
    item = dict(updated)
    item.pop("config_json", None)
    item["enabled"] = bool(item["enabled"])
    item["config"] = _mask_config(merged)
    return item


@app.post(f"{API_PREFIX}/integrations/test/{{provider}}", tags=["Integrations"])
def test_integration(provider: str) -> dict[str, Any]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM integrations WHERE provider = ?", (provider,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Integration provider not found.")
        cfg = json.loads(row["config_json"] or "{}")
    outcome = test_integration_connection(provider, cfg)
    with get_conn() as conn:
        conn.execute(
            "UPDATE integrations SET last_status = ?, last_checked_at = ?, updated_at = ? WHERE provider = ?",
            (outcome["status"], utc_now_iso(), utc_now_iso(), provider),
        )
    return outcome


@app.get(f"{API_PREFIX}/api-keys", tags=["Integrations"])
def list_api_keys() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, name, key_prefix, scopes, last_used_at, created_at FROM api_keys ORDER BY id DESC"
        ).fetchall()
    return [dict(r) for r in rows]


@app.post(f"{API_PREFIX}/api-keys", status_code=201, tags=["Integrations"])
def create_api_key(payload: ApiKeyCreate) -> dict[str, Any]:
    raw_key, prefix, key_hash = generate_api_key()
    now = utc_now_iso()
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO api_keys (name, key_prefix, key_hash, scopes, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (payload.name.strip(), prefix, key_hash, payload.scopes.strip(), now),
        )
        key_id = int(cur.lastrowid)
    return {
        "id": key_id,
        "name": payload.name.strip(),
        "key_prefix": prefix,
        "api_key": raw_key,  # Shown once upon creation
        "scopes": payload.scopes.strip(),
        "created_at": now,
    }


@app.delete(f"{API_PREFIX}/api-keys/{{key_id}}", tags=["Integrations"])
def delete_api_key(key_id: int) -> dict[str, bool]:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM api_keys WHERE id = ?", (key_id,))
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="API key not found.")
    return {"deleted": True}


# ---------------------------------------------------------------------------
# API Routes: SEO Utility Tools & WordPress Sync
# ---------------------------------------------------------------------------

@app.post(f"{API_PREFIX}/tools/meta-generator", tags=["Tools"])
def meta_generator(payload: MetaGeneratorRequest) -> dict[str, str]:
    return generate_meta_and_schema(
        title=payload.title,
        description=payload.description,
        url=payload.url,
        image_url=payload.image_url,
        site_name=payload.site_name,
        schema_type=payload.schema_type,
        author=payload.author,
        canonical=payload.canonical,
        robots=payload.robots,
    )


@app.post(f"{API_PREFIX}/tools/robots-check", tags=["Tools"])
def robots_check(payload: RobotsCheckRequest) -> dict[str, Any]:
    return check_robots_txt(payload.robots_content, payload.user_agent, payload.path)


@app.post(f"{API_PREFIX}/wordpress/sync", status_code=201, tags=["WordPress"])
def wordpress_sync(
    payload: WordPressSyncRequest,
    api_key_meta: dict[str, Any] = Depends(verify_api_key),
) -> dict[str, Any]:
    """Receive rendered HTML from the WordPress plugin or PHP client and return an SEO audit."""
    report = analyze_html(
        html=payload.html,
        url=payload.url,
        target_keyword=payload.target_keyword,
        source_type="wordpress",
    )
    with get_conn() as conn:
        audit_id = insert_audit(conn, report, project_id=payload.project_id)
    return {
        "audit_id": audit_id,
        "post_id": payload.post_id,
        "authenticated_as": api_key_meta["name"],
        "overall_score": report["scores"]["overall"],
        "scores": report["scores"],
        "issue_counts": report["issue_counts"],
        "issues": report["issues"][:20],
    }


# ---------------------------------------------------------------------------
# Static Frontend Mount
# ---------------------------------------------------------------------------

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend assets missing.")
    return FileResponse(str(index_path))
