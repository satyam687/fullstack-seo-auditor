"""Single-command launcher for SitePulse SEO."""

import os

import uvicorn


def main() -> None:
    host = os.getenv("SITEPULSE_HOST", "127.0.0.1")
    port = int(os.getenv("SITEPULSE_PORT", "8000"))
    reload_flag = os.getenv("SITEPULSE_RELOAD", "false").lower() == "true"
    print(f"Starting SitePulse SEO at http://{host}:{port}  (API docs: http://{host}:{port}/docs)")
    uvicorn.run("backend.main:app", host=host, port=port, reload=reload_flag)


if __name__ == "__main__":
    main()
