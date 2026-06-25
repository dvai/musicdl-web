#!/usr/bin/env python3
"""Standalone macOS app entry point for musicdl Web."""
from __future__ import annotations

import os
import sys
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path
from threading import Thread


PORT = os.environ.get("MUSICDL_WEB_PORT", "8765")
URL = f"http://127.0.0.1:{PORT}/"
HEALTH_URL = f"{URL}api/health"


def resource_path(relative_path: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    return base / relative_path


def user_dir(relative_path: str) -> Path:
    path = Path.home() / relative_path
    path.mkdir(parents=True, exist_ok=True)
    return path


def is_healthy() -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=1) as response:
            return response.status == 200
    except Exception:
        return False


def configure_environment() -> Path:
    app_support = user_dir("Library/Application Support/Musicdl Web")
    downloads = user_dir("Music/Musicdl Web Downloads")
    log_dir = user_dir("Library/Logs/musicdl")
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))

    os.environ.setdefault("MUSICDL_WEB_PORT", PORT)
    os.environ.setdefault("MUSICDL_WEB_UI_DIR", str(resource_path("web")))
    os.environ.setdefault("MUSICDL_WEB_REPO_ROOT", str(base))
    os.environ.setdefault("MUSICDL_WEB_CONFIG_PATH", str(app_support / "config.json"))
    os.environ.setdefault("MUSICDL_WEB_DOWNLOAD_DIR", str(downloads))
    return log_dir / "standalone.log"


def run_server(log_path: Path) -> None:
    try:
        from web import server

        server.main()
    except Exception:
        with log_path.open("a", encoding="utf-8") as fp:
            traceback.print_exc(file=fp)


def main() -> int:
    log_path = configure_environment()

    if is_healthy():
        webbrowser.open(URL)
        return 0

    thread = Thread(target=run_server, args=(log_path,), daemon=True)
    thread.start()

    for _ in range(30):
        if is_healthy():
            webbrowser.open(URL)
            break
        time.sleep(1)
    else:
        with log_path.open("a", encoding="utf-8") as fp:
            fp.write("Web service did not become healthy within 30 seconds.\n")
        webbrowser.open(URL)

    while True:
        time.sleep(3600)


if __name__ == "__main__":
    raise SystemExit(main())
