#!/usr/bin/env python3
"""Start the local musicdl Web UI with API support."""
from pathlib import Path
import runpy


if __name__ == "__main__":
    server_path = Path(__file__).resolve().parent / "examples" / "musicdl-web-ui" / "server.py"
    runpy.run_path(str(server_path), run_name="__main__")
