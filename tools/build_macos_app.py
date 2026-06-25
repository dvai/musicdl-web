#!/usr/bin/env python3
"""Build a small macOS .app launcher for the local musicdl Web UI."""
from __future__ import annotations

import plistlib
import shutil
import subprocess
from pathlib import Path


APP_NAME = "Musicdl Web"
BUNDLE_ID = "local.musicdl.web"
PORT = "8765"


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    app_root = repo_root / "dist" / f"{APP_NAME}.app"
    contents_dir = app_root / "Contents"
    macos_dir = contents_dir / "MacOS"
    resources_dir = contents_dir / "Resources"
    bundled_app_dir = resources_dir / "app"
    bundled_venv_dir = resources_dir / "venv"

    if app_root.exists():
        shutil.rmtree(app_root)
    macos_dir.mkdir(parents=True)
    bundled_app_dir.mkdir(parents=True)

    for name in ("musicdl", "web", "tests"):
        shutil.copytree(
            repo_root / name,
            bundled_app_dir / name,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
            symlinks=True,
        )
    for name in ("run_web_ui.py", "requirements.txt", "README.md", "LICENSE"):
        shutil.copy2(repo_root / name, bundled_app_dir / name)
    shutil.copytree(
        repo_root / ".venv",
        bundled_venv_dir,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store"),
        symlinks=True,
    )

    launcher = macos_dir / "musicdl-web"
    launcher.write_text(
        f"""#!/bin/zsh
set -u

SCRIPT_DIR="$(cd "$(/usr/bin/dirname "$0")" && pwd -P)"
APP_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd -P)"
PROJECT_DIR="$APP_ROOT/Contents/Resources/app"
PORT="${{MUSICDL_WEB_PORT:-{PORT}}}"
URL="http://127.0.0.1:${{PORT}}/"
HEALTH_URL="${{URL}}api/health"
PYTHON="$APP_ROOT/Contents/Resources/venv/bin/python"
PID_FILE="${{TMPDIR:-/tmp}}/musicdl-web-ui.pid"
LOG_DIR="$HOME/Library/Logs/musicdl"
APP_SUPPORT_DIR="$HOME/Library/Application Support/Musicdl Web"
DOWNLOAD_DIR="$HOME/Music/Musicdl Web Downloads"

mkdir -p "$LOG_DIR" 2>/dev/null || LOG_DIR="${{TMPDIR:-/tmp}}/musicdl"
mkdir -p "$LOG_DIR" 2>/dev/null
mkdir -p "$APP_SUPPORT_DIR" "$DOWNLOAD_DIR" 2>/dev/null
LOG_FILE="$LOG_DIR/web-ui.log"
CONFIG_PATH="$APP_SUPPORT_DIR/config.json"

show_error() {{
  /usr/bin/osascript -e "display alert \\"Musicdl Web 启动失败\\" message \\"$1\\" as critical" >/dev/null 2>&1
}}

is_healthy() {{
  /usr/bin/curl -fsS "$HEALTH_URL" >/dev/null 2>&1
}}

if is_healthy; then
  /usr/bin/open "$URL"
  exit 0
fi

if [ ! -x "$PYTHON" ]; then
  PYTHON="$(/usr/bin/command -v python3 || true)"
fi

if [ -z "$PYTHON" ] || [ ! -x "$PYTHON" ]; then
  show_error "未找到可用 Python。请重新运行 tools/build_macos_app.py 生成应用。"
  exit 1
fi

if [ -f "$PID_FILE" ]; then
  OLD_PID="$(/bin/cat "$PID_FILE" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && /bin/kill -0 "$OLD_PID" >/dev/null 2>&1; then
    for _ in {{1..30}}; do
      if is_healthy; then
        /usr/bin/open "$URL"
        exit 0
      fi
      /bin/sleep 1
    done
  fi
fi

cd "$PROJECT_DIR" || {{
  show_error "无法进入项目目录：$PROJECT_DIR"
  exit 1
}}

MUSICDL_WEB_PORT="$PORT" MUSICDL_WEB_CONFIG_PATH="$CONFIG_PATH" MUSICDL_WEB_DOWNLOAD_DIR="$DOWNLOAD_DIR" /usr/bin/nohup "$PYTHON" "$PROJECT_DIR/run_web_ui.py" >> "$LOG_FILE" 2>&1 &
SERVER_PID=$!
echo "$SERVER_PID" > "$PID_FILE"

for _ in {{1..30}}; do
  if is_healthy; then
    /usr/bin/open "$URL"
    exit 0
  fi
  if ! /bin/kill -0 "$SERVER_PID" >/dev/null 2>&1; then
    break
  fi
  /bin/sleep 1
done

show_error "服务未能在 30 秒内启动。日志：$LOG_FILE"
exit 1
""",
        encoding="utf-8",
    )
    launcher.chmod(0o755)

    plist = {
        "CFBundleDevelopmentRegion": "zh_CN",
        "CFBundleExecutable": "musicdl-web",
        "CFBundleIdentifier": BUNDLE_ID,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": APP_NAME,
        "CFBundleDisplayName": APP_NAME,
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.0",
        "CFBundleVersion": "1",
        "LSMinimumSystemVersion": "10.15",
        "LSUIElement": True,
        "NSHighResolutionCapable": True,
    }
    with (contents_dir / "Info.plist").open("wb") as fp:
        plistlib.dump(plist, fp)
    (contents_dir / "PkgInfo").write_text("APPL????", encoding="ascii")
    subprocess.run(["/usr/bin/xattr", "-cr", str(app_root)], check=False)

    print(app_root)


if __name__ == "__main__":
    main()
