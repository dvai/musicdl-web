#!/usr/bin/env python3
"""Build a standalone Windows executable folder with PyInstaller.

Run this script on Windows. PyInstaller does not cross-compile Windows exe files
from macOS.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


APP_NAME = "Musicdl Web"
ZIP_NAME = "Musicdl-Web-windows-x64"


def pyinstaller_path(repo_root: Path) -> Path:
    if os.name == "nt":
        return repo_root / ".venv" / "Scripts" / "pyinstaller.exe"
    return repo_root / ".venv" / "bin" / "pyinstaller"


def data_arg(src: Path, dest: str) -> str:
    separator = ";" if os.name == "nt" else ":"
    return f"{src}{separator}{dest}"


def main() -> None:
    if os.name != "nt":
        raise SystemExit("Windows exe must be built on Windows. Run this script in a Windows environment.")

    repo_root = Path(__file__).resolve().parents[1]
    dist_path = repo_root / "dist" / "windows"
    work_path = repo_root / "build" / "pyinstaller-windows"
    spec_path = repo_root / "build" / "spec-windows"
    config_path = repo_root / "build" / "pyinstaller-config-windows"
    app_dir = dist_path / APP_NAME

    pyinstaller = pyinstaller_path(repo_root)
    if not pyinstaller.exists():
        raise SystemExit("PyInstaller is not installed. Run: .venv\\Scripts\\python -m pip install pyinstaller")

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
        data_arg(repo_root / "web", "web"),
        "--add-data",
        data_arg(repo_root / "musicdl" / "modules" / "js", "musicdl/modules/js"),
        "--add-data",
        data_arg(repo_root / "musicdl" / "modules" / "wvds", "musicdl/modules/wvds"),
        "--hidden-import",
        "web.server",
        "--hidden-import",
        "musicdl.modules.sources",
        str(repo_root / "tools" / "standalone_app.py"),
    ]
    env = {**os.environ, "PYINSTALLER_CONFIG_DIR": str(config_path)}
    subprocess.run(command, cwd=repo_root, check=True, env=env)

    exe_path = app_dir / f"{APP_NAME}.exe"
    if not exe_path.exists():
        raise SystemExit(f"Exe was not created: {exe_path}")

    archive_base = dist_path / ZIP_NAME
    shutil.make_archive(str(archive_base), "zip", root_dir=dist_path, base_dir=APP_NAME)
    print(exe_path)
    print(f"{archive_base}.zip")


if __name__ == "__main__":
    main()
