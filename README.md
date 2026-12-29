<img width="1366" height="617" alt="Screenshot (555)" src="https://github.com/user-attachments/assets/4edad0d2-b457-4b93-9d37-4dc20176b119" />


<img width="1366" height="631" alt="Screenshot (556)" src="https://github.com/user-attachments/assets/2cdfac48-b016-443c-a915-9a662f1ad43a" />


<img width="1366" height="616" alt="Screenshot (558)" src="https://github.com/user-attachments/assets/ec560d43-38cb-497d-ad94-25555f6e19f7" />



<img width="1366" height="607" alt="Screenshot (560)" src="https://github.com/user-attachments/assets/92244c8c-e172-4ea0-9d57-f23468ac82c7" />


# SitePulse SEO — Custom Full-Stack SEO Tool

A complete, modular, API-first **Custom SEO Tool** built with full-stack software architecture, featuring a technical & on-page SEO auditing engine, keyword tracker, project manager, meta/schema generator, robots.txt tester, interactive dashboard, **PHP 8+ SDK/bridge**, and a **WordPress Connector plugin**.

## Architecture

```text
freecher/
├── backend/
│   ├── config.py          # Centralized env-based config & fetch limits
│   ├── database.py        # SQLite schema (WAL mode), API key hashing & demo seeding
│   ├── seo_analyzer.py    # SSRF-safe crawler + on-page, technical, content, schema & perf engine
│   ├── integrations.py    # PageSpeed Insights, Google Search Console & WordPress adapters
│   └── main.py            # Versioned FastAPI REST API (/api/v1) + exports + static serving
├── frontend/
│   ├── index.html         # Semantic multi-view dashboard UI
│   ├── styles.css         # Responsive modern CSS3 design system
│   └── app.js             # Modular vanilla JS client with SVG charts & gauges
├── php/
│   ├── SitePulseClient.php # PHP 8+ cURL REST SDK (SitePulse\SeoClient)
│   └── api-bridge.php     # Standalone PHP proxy endpoint for LAMP/shared hosts
├── wordpress-plugin/
│   └── sitepulse-seo/     # Ready-to-install WP plugin with metabox, AJAX audit & auto-sync
├── tests/
│   └── test_seo_tool.py   # Pytest suite covering analyzer, SSRF guard & all API routes
├── requirements.txt
└── run.py                 # One-command launcher
```

## Quick Start

1. **Install dependencies** (Python 3.11+):
   ```bash
   pip install -r requirements.txt
   ```
2. **Launch the platform**:
   ```bash
   python run.py
   ```
3. **Open in browser**:
   - Dashboard UI: `http://127.0.0.1:8000`
   - Interactive OpenAPI / Swagger docs: `http://127.0.0.1:8000/docs`

Demo projects, historical audits, and tracked keywords are automatically seeded on first run into `data/sitepulse.db`.

## Key Features

- **SEO Auditing Engine (`Live URL`, `Paste HTML`, or `Load Sample`)**:
  - Weighted 0–100 overall score across **On-Page**, **Technical**, **Content**, **Social & Schema**, and **Performance**.
  - Checks `<title>`, meta description, H1 & heading hierarchy skips, keyword density/placement, Flesch readability, image ALT/dimensions/lazy-loading, internal/external/empty links, HTTPS, canonical, `robots` (`noindex`), viewport, charset, `lang`, Open Graph, Twitter Card, JSON-LD parsing, render-blocking scripts, HTML payload size, DOM node count, `robots.txt`, and `sitemap.xml`.
  - Live **Google SERP preview**, severity-filtered findings, copy-ready fix snippets, and **Export to HTML / CSV / JSON**.
- **Project & Keyword Management**:
  - Organize domains/clients and track keyword rankings, rank deltas, monthly volume, difficulty, and intent.
- **Built-in SEO Utility Tools**:
  - Meta Tag, Open Graph, Twitter Card & JSON-LD Schema generator with live preview.
  - `robots.txt` rule tester for any user-agent and path.
- **API & Integrations**:
  - Configurable connectors for **Google Search Console**, **Google PageSpeed Insights**, and **WordPress REST API** (sensitive values masked in API responses).
  - SHA-256 hashed API keys (`X-API-Key` header) for the **PHP SDK** and **WordPress plugin**.

## API Endpoints (`/api/v1`)

| Method | Endpoint | Purpose |
|--------|----------|---------|
| `GET` | `/api/v1/health` | Service health & audit count |
| `GET` | `/api/v1/dashboard` | KPIs, score trend, recurring issues, recent audits |
| `POST` | `/api/v1/audits` | Run audit (`mode`: `url`, `html`, or `sample`) |
| `GET` | `/api/v1/audits/{id}/export?format=html\|csv\|json` | Export downloadable report |
| `CRUD` | `/api/v1/projects` | Manage client/site projects |
| `CRUD` | `/api/v1/keywords` | Manage tracked keywords |
| `GET/PUT` | `/api/v1/integrations` | Configure connectors & test connectivity |
| `GET/POST/DELETE` | `/api/v1/api-keys` | Manage hashed API keys |
| `POST` | `/api/v1/tools/meta-generator` | Generate meta + JSON-LD snippet |
| `POST` | `/api/v1/tools/robots-check` | Evaluate robots.txt crawl rules |
| `POST` | `/api/v1/wordpress/sync` | Authenticated endpoint (`X-API-Key`) for WordPress/PHP |

## PHP & WordPress Integration

- **PHP 8+ SDK**: Require `php/SitePulseClient.php` and instantiate `new \SitePulse\SeoClient($baseUrl, $apiKey)`.
- **PHP Bridge**: Deploy `php/api-bridge.php` on LAMP/shared hosting with `SITEPULSE_API_URL` and `SITEPULSE_API_KEY`.
- **WordPress Plugin**: Copy `wordpress-plugin/sitepulse-seo/` into `wp-content/plugins/`, activate it, and configure your API URL + API Key under **Settings → SitePulse SEO**.

## Security Notes

- **SSRF Protection**: Live URL audits allow only `http://` / `https://`, resolve DNS before requesting, and block loopback, private, link-local, reserved, and unspecified IP ranges (set `SITEPULSE_ALLOW_PRIVATE_URLS=true` only in isolated local testing).
- **Secrets & API Keys**: API keys are returned once at creation and stored as SHA-256 hashes. Integration secrets are masked on read and preserved on save when unchanged.
- **WordPress Hardening**: Uses `ABSPATH` guards, nonce verification, capability checks (`manage_options` / `edit_post`), sanitization, and output escaping.

## Running Tests

```bash
pytest -v
```
