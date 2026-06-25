#!/usr/bin/env python3
"""Build a standalone macOS app with PyInstaller."""
from __future__ import annotations

import shutil
import subprocess
import sys
import os
from pathlib import Path


APP_NAME = "Musicdl Web"


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    dist_path = repo_root / "dist-standalone"
    work_path = repo_root / "build" / "pyinstaller"
    spec_path = repo_root / "build" / "spec"
    config_path = repo_root / "build" / "pyinstaller-config"
    app_path = dist_path / f"{APP_NAME}.app"

    pyinstaller = repo_root / ".venv" / "bin" / "pyinstaller"
    if not pyinstaller.exists():
        raise SystemExit("PyInstaller is not installed. Run: .venv/bin/python -m pip install pyinstaller")

    for path in (dist_path, work_path, spec_path, config_path):
        if path.exists():
            shutil.rmtree(path)
    dist_path.mkdir(parents=True)
    work_path.mkdir(parents=True)
    spec_path.mkdir(parents=True)

    command = [
        str(pyinstaller),
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        APP_NAME,
        "--distpath",
        str(dist_path),
        "--workpath",
        str(work_path),
        "--specpath",
        str(spec_path),
        "--paths",
        str(repo_root),
        "--add-data",
        f"{repo_root / 'web'}:web",
        "--add-data",
        f"{repo_root / 'musicdl' / 'modules' / 'js'}:musicdl/modules/js",
        "--add-data",
        f"{repo_root / 'musicdl' / 'modules' / 'wvds'}:musicdl/modules/wvds",
        "--hidden-import",
        "web.server",
        "--hidden-import",
        "musicdl.modules.sources",
        str(repo_root / "tools" / "standalone_app.py"),
    ]
    env = {**os.environ, "PYINSTALLER_CONFIG_DIR": str(config_path)}
    subprocess.run(command, cwd=repo_root, check=True, env=env)

    if not app_path.exists():
        raise SystemExit(f"App was not created: {app_path}")

    subprocess.run(["/usr/bin/xattr", "-cr", str(app_path)], check=False)
    subprocess.run(["/usr/bin/codesign", "--force", "--deep", "--sign", "-", str(app_path)], check=True)

    print(app_path)


if __name__ == "__main__":
    main()
