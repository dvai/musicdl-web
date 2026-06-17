#!/usr/bin/env python3
"""
Local web UI server for musicdl.

Run from this directory:
    python3 server.py
"""
from __future__ import annotations

import json
import os
import sys
import uuid
import mimetypes
from http import HTTPStatus
from pathlib import Path
from functools import partial
from urllib.parse import quote, unquote
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from concurrent.futures import ThreadPoolExecutor


UI_DIR = Path(__file__).resolve().parent
REPO_ROOT = UI_DIR.parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from musicdl import musicdl  # noqa: E402
from musicdl.modules import MusicClientBuilder, SongInfo  # noqa: E402


SEARCH_CACHE: dict[str, SongInfo] = {}
JOBS: dict[str, dict] = {}
EXECUTOR = ThreadPoolExecutor(max_workers=3)
CONFIG_PATH = REPO_ROOT / ".musicdl-web-ui.json"
DEFAULT_DOWNLOAD_DIR = str((REPO_ROOT / "musicdl_outputs").resolve())
DEFAULT_SOURCES = [
    "MiguMusicClient",
    "NeteaseMusicClient",
    "QQMusicClient",
    "KuwoMusicClient",
    "QianqianMusicClient",
]
DEFAULT_SEARCH_LIMIT_PER_SOURCE = 50
MAX_SEARCH_LIMIT_PER_SOURCE = 200


def clamp_int(value, default: int, lower: int, upper: int) -> int:
    try:
        number = int(value)
    except Exception:
        number = default
    return max(lower, min(upper, number))


def clean_text(value, fallback: str = "") -> str:
    if value is None:
        return fallback
    text = str(value).strip()
    return "" if text in {"None", "NULL", "null", "none"} else text


def load_config() -> dict:
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    download_dir = clean_text(data.get("downloadDir"), DEFAULT_DOWNLOAD_DIR)
    return {"downloadDir": download_dir}


def save_config(data: dict) -> dict:
    config = load_config()
    if "downloadDir" in data:
        config["downloadDir"] = prepare_download_dir(data["downloadDir"])
    CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return config


def prepare_download_dir(value) -> str:
    raw = clean_text(value, DEFAULT_DOWNLOAD_DIR)
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = REPO_ROOT / path
    path = path.resolve()
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def song_to_payload(song: SongInfo, item_id: str) -> dict:
    quality = clean_text(song.ext, "audio").upper().removeprefix(".")
    return {
        "id": item_id,
        "title": clean_text(song.song_name, "未命名歌曲"),
        "artist": clean_text(song.singers, "未知歌手"),
        "album": clean_text(song.album, "未知专辑"),
        "duration": clean_text(song.duration, "--:--"),
        "size": clean_text(song.file_size, "--"),
        "quality": quality,
        "source": clean_text(song.source, "Unknown"),
        "rootSource": clean_text(song.root_source),
        "cover": clean_text(song.cover_url),
        "downloadable": bool(song.with_valid_download_url),
    }


def response_json(handler: SimpleHTTPRequestHandler, status: int, payload: dict) -> None:
    body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def response_file(handler: SimpleHTTPRequestHandler, path: Path) -> None:
    if (not path.exists()) or (not path.is_file()):
        response_json(handler, HTTPStatus.NOT_FOUND, {"ok": False, "error": "文件不存在"})
        return
    content_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(path.stat().st_size))
    handler.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(path.name)}")
    handler.end_headers()
    with path.open("rb") as fp:
        while chunk := fp.read(1024 * 1024):
            handler.wfile.write(chunk)


def read_json(handler: SimpleHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length", "0") or 0)
    if length <= 0:
        return {}
    raw = handler.rfile.read(length)
    return json.loads(raw.decode("utf-8"))


def run_download(job_id: str, item_ids: list[str], download_dir: str) -> None:
    JOBS[job_id].update({"status": "running", "message": "正在下载"})
    selected = [SongInfo.fromdict(SEARCH_CACHE[item_id].todict()) for item_id in item_ids if item_id in SEARCH_CACHE]
    if not selected:
        JOBS[job_id].update({"status": "error", "message": "未找到可下载的歌曲，请重新搜索"})
        return
    try:
        download_dir = prepare_download_dir(download_dir)
        for song in selected:
            song.work_dir = download_dir
        client = musicdl.MusicClient(music_sources=sorted({song.source for song in selected if song.source}))
        downloaded = client.download(selected)
        JOBS[job_id].update(
            {
                "status": "done",
                "message": f"完成下载 {len(downloaded)} 首歌曲，已保存到 {download_dir}",
                "downloadDir": download_dir,
                "downloads": [song.todict() for song in downloaded],
            }
        )
    except Exception as exc:
        JOBS[job_id].update({"status": "error", "message": str(exc)})


class MusicdlWebHandler(SimpleHTTPRequestHandler):
    server_version = "musicdl-web-ui/1.0"

    def do_GET(self) -> None:
        path = unquote(self.path.split("?", 1)[0])
        if path == "/api/health":
            config = load_config()
            response_json(
                self,
                HTTPStatus.OK,
                {
                    "ok": True,
                    "config": config,
                    "defaultSources": DEFAULT_SOURCES,
                    "sources": sorted(MusicClientBuilder.REGISTERED_MODULES.keys()),
                },
            )
            return
        if path == "/api/config":
            response_json(self, HTTPStatus.OK, {"ok": True, "config": load_config()})
            return
        if path.startswith("/api/jobs/"):
            parts = path.strip("/").split("/")
            if len(parts) == 5 and parts[:2] == ["api", "jobs"] and parts[3] == "files":
                job = JOBS.get(parts[2])
                try:
                    file_index = int(parts[4])
                    save_path = Path(job["downloads"][file_index]["_save_path"] or job["downloads"][file_index]["save_path"])
                except Exception:
                    response_json(self, HTTPStatus.NOT_FOUND, {"ok": False, "error": "文件不在任务结果中"})
                    return
                response_file(self, save_path)
                return
            job_id = path.rsplit("/", 1)[-1]
            response_json(self, HTTPStatus.OK, {"ok": job_id in JOBS, "job": JOBS.get(job_id)})
            return
        super().do_GET()

    def do_POST(self) -> None:
        path = unquote(self.path.split("?", 1)[0])
        try:
            if path == "/api/search":
                data = read_json(self)
                keyword = clean_text(data.get("keyword"))
                sources = [clean_text(s) for s in data.get("sources", []) if clean_text(s)]
                sources = sources or DEFAULT_SOURCES
                limit_per_source = clamp_int(data.get("limitPerSource"), DEFAULT_SEARCH_LIMIT_PER_SOURCE, 5, MAX_SEARCH_LIMIT_PER_SOURCE)
                if not keyword:
                    response_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": "请输入搜索关键词"})
                    return
                search_cfg = {
                    source: {
                        "search_size_per_source": limit_per_source,
                        "search_size_per_page": min(20, limit_per_source),
                    }
                    for source in sources
                }
                client = musicdl.MusicClient(music_sources=sources, init_music_clients_cfg=search_cfg)
                search_results = client.search(keyword=keyword)
                items = []
                counts = {}
                for songs in search_results.values():
                    for song in songs[:limit_per_source]:
                        item_id = uuid.uuid4().hex
                        SEARCH_CACHE[item_id] = song
                        items.append(song_to_payload(song, item_id))
                        counts[song.source] = counts.get(song.source, 0) + 1
                response_json(self, HTTPStatus.OK, {"ok": True, "items": items, "limitPerSource": limit_per_source, "counts": counts})
                return
            if path == "/api/config":
                config = save_config(read_json(self))
                response_json(self, HTTPStatus.OK, {"ok": True, "config": config})
                return
            if path == "/api/download":
                data = read_json(self)
                item_ids = [clean_text(item_id) for item_id in data.get("ids", []) if clean_text(item_id)]
                download_dir = prepare_download_dir(data.get("downloadDir") or load_config().get("downloadDir"))
                if not item_ids:
                    response_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": "请选择要下载的歌曲"})
                    return
                job_id = uuid.uuid4().hex
                JOBS[job_id] = {"id": job_id, "status": "queued", "message": "已加入下载队列", "downloadDir": download_dir, "total": len(item_ids)}
                EXECUTOR.submit(run_download, job_id, item_ids, download_dir)
                response_json(self, HTTPStatus.ACCEPTED, {"ok": True, "job": JOBS[job_id]})
                return
            response_json(self, HTTPStatus.NOT_FOUND, {"ok": False, "error": "API not found"})
        except Exception as exc:
            response_json(self, HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})


def main() -> None:
    os.chdir(REPO_ROOT)
    port = int(os.environ.get("MUSICDL_WEB_PORT", "8765"))
    handler = partial(MusicdlWebHandler, directory=str(UI_DIR))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"musicdl Web UI running at http://127.0.0.1:{port}/")
    print("Press Ctrl+C to stop.")
    server.serve_forever()


if __name__ == "__main__":
    main()
