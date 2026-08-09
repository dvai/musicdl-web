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
import re
import requests
from http import HTTPStatus
from pathlib import Path
from functools import partial
from inspect import signature
from contextlib import suppress
from urllib.parse import parse_qs, quote, unquote, urlparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from concurrent.futures import ThreadPoolExecutor


UI_DIR = Path(os.environ.get("MUSICDL_WEB_UI_DIR", Path(__file__).resolve().parent)).expanduser().resolve()
REPO_ROOT = Path(os.environ.get("MUSICDL_WEB_REPO_ROOT", UI_DIR.parent)).expanduser().resolve()
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from musicdl import musicdl  # noqa: E402
from musicdl.modules import MusicClientBuilder, SongInfo, SongInfoUtils  # noqa: E402


SEARCH_CACHE: dict[str, SongInfo] = {}
PLAYLIST_TRACK_CACHE: dict[str, dict] = {}
JOBS: dict[str, dict] = {}
EXECUTOR = ThreadPoolExecutor(max_workers=3)
CONFIG_PATH = Path(os.environ.get("MUSICDL_WEB_CONFIG_PATH", REPO_ROOT / ".musicdl-web-ui.json")).expanduser()
DEFAULT_DOWNLOAD_DIR = str(Path(os.environ.get("MUSICDL_WEB_DOWNLOAD_DIR", REPO_ROOT / "musicdl_outputs")).expanduser().resolve())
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
    accounts = data.get("accounts") if isinstance(data.get("accounts"), dict) else {}
    return {"downloadDir": download_dir, "accounts": accounts}


def save_config(data: dict) -> dict:
    config = load_config()
    if "downloadDir" in data:
        config["downloadDir"] = prepare_download_dir(data["downloadDir"])
    if "accounts" in data and isinstance(data["accounts"], dict):
        config["accounts"] = {**config.get("accounts", {}), **data["accounts"]}
    CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return config


def public_config(config: dict) -> dict:
    accounts = {}
    for platform, account in (config.get("accounts") or {}).items():
        accounts[platform] = {
            "uid": clean_text(account.get("uid")),
            "uin": clean_text(account.get("uin")),
            "hasCookies": bool(clean_text(account.get("cookies"))),
        }
    return {"downloadDir": config.get("downloadDir"), "accounts": accounts}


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


def extract_cookie_dict(cookie_text: str) -> dict:
    cookies = {}
    for part in clean_text(cookie_text).split(";"):
        if "=" in part:
            key, value = part.split("=", 1)
            cookies[key.strip()] = value.strip()
    return cookies


def extract_netease_uid(value: str) -> str:
    text = clean_text(value)
    if not text:
        return ""
    parsed = urlparse(text)
    if parsed.fragment:
        query = parse_qs(urlparse(parsed.fragment).query)
        if query.get("id"):
            return clean_text(query["id"][0])
    query = parse_qs(parsed.query)
    if query.get("id"):
        return clean_text(query["id"][0])
    match = re.search(r"(?:user/home|user)\D+(\d+)", text)
    return match.group(1) if match else re.sub(r"\D", "", text)


def extract_qq_uin(value: str) -> str:
    text = clean_text(value)
    if not text:
        return ""
    cookie_uin = extract_cookie_dict(text).get("uin") or extract_cookie_dict(text).get("musicid")
    if cookie_uin:
        return re.sub(r"\D", "", cookie_uin)
    match = re.search(r"(?:uin|id)=([^&#]+)", text)
    return re.sub(r"\D", "", match.group(1)) if match else re.sub(r"\D", "", text)


def infer_netease_uid(cookies: dict) -> str:
    try:
        resp = requests.get("https://music.163.com/api/nuser/account/get", headers={"Referer": "https://music.163.com/", "User-Agent": "Mozilla/5.0"}, cookies=cookies, timeout=15)
        data = resp.json()
        return clean_text(((data.get("account") or {}).get("id")))
    except Exception:
        return ""


def list_netease_playlists(account: dict) -> list[dict]:
    cookies = extract_cookie_dict(account.get("cookies"))
    uid = extract_netease_uid(account.get("uid")) or infer_netease_uid(cookies)
    if not uid:
        raise ValueError("请填写网易云用户 ID / 主页链接，或提供可识别账号的 Cookie")
    resp = requests.get(
        "https://music.163.com/api/user/playlist/",
        params={"uid": uid, "limit": 1000, "offset": 0},
        headers={"Referer": f"https://music.163.com/#/user/home?id={uid}", "User-Agent": "Mozilla/5.0"},
        cookies=cookies,
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    return [
        {
            "platform": "netease",
            "id": clean_text(item.get("id")),
            "title": clean_text(item.get("name"), "未命名歌单"),
            "count": item.get("trackCount") or 0,
            "cover": clean_text(item.get("coverImgUrl")),
            "url": f"https://music.163.com/#/playlist?id={item.get('id')}",
        }
        for item in data.get("playlist", [])
    ]


def list_qq_playlists(account: dict) -> list[dict]:
    cookies = extract_cookie_dict(account.get("cookies"))
    uin = extract_qq_uin(account.get("uin")) or extract_qq_uin(account.get("cookies"))
    if not uin:
        raise ValueError("请填写 QQ 号 / uin，或提供包含 uin/musicid 的 QQ 音乐 Cookie")
    resp = requests.get(
        "https://c.y.qq.com/rsc/fcgi-bin/fcg_user_created_diss",
        params={"hostuin": uin, "sin": 0, "size": 200, "format": "json", "g_tk": 5381},
        headers={"Referer": f"https://y.qq.com/n/ryqq/profile/{uin}", "User-Agent": "Mozilla/5.0"},
        cookies=cookies,
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    data_node = data.get("data") if isinstance(data.get("data"), dict) else {}
    raw_items = data.get("disslist") or data.get("list") or data_node.get("disslist") or data_node.get("list") or []
    return [
        {
            "platform": "qq",
            "id": clean_text(item.get("tid") or item.get("dissid") or item.get("dirid")),
            "title": clean_text(item.get("diss_name") or item.get("title") or item.get("dirname"), "未命名歌单"),
            "count": item.get("song_cnt") or item.get("songnum") or 0,
            "cover": clean_text(item.get("diss_cover") or item.get("picurl")),
            "url": f"https://y.qq.com/n/ryqq/playlist/{item.get('tid') or item.get('dissid') or item.get('dirid')}",
        }
        for item in raw_items
        if item.get("tid") or item.get("dissid") or item.get("dirid")
    ]


def platform_source(platform: str) -> str:
    platform = clean_text(platform).lower()
    if platform == "qq":
        return "QQMusicClient"
    if platform == "netease":
        return "NeteaseMusicClient"
    raise ValueError("仅支持 QQ 音乐和网易云音乐")


def extract_playlist_id(platform: str, playlist_url: str) -> str:
    text = clean_text(playlist_url)
    parsed = urlparse(text)
    if platform == "netease" and parsed.fragment:
        fragment_query = parse_qs(urlparse(parsed.fragment).query)
        if fragment_query.get("id"):
            return clean_text(fragment_query["id"][0])
    query = parse_qs(parsed.query)
    if query.get("id"):
        return clean_text(query["id"][0])
    return parsed.path.strip("/").split("/")[-1].removesuffix(".html").removesuffix(".htm")


def preview_song_payload(platform: str, song: dict, index: int) -> dict:
    item_id = uuid.uuid4().hex
    PLAYLIST_TRACK_CACHE[item_id] = {"platform": platform, "raw": song}
    if platform == "netease":
        artists = song.get("ar") or song.get("artists") or []
        album = song.get("al") or song.get("album") or {}
        duration_ms = song.get("dt") or song.get("duration") or 0
        title = clean_text(song.get("name"), "未命名歌曲")
        artist = ", ".join(clean_text(artist.get("name")) for artist in artists if clean_text(artist.get("name"))) or "未知歌手"
        album_name = clean_text(album.get("name"), "未知专辑")
        cover = clean_text(album.get("picUrl") or album.get("pic_url"))
    else:
        artists = song.get("singer") or []
        album = song.get("album") or {}
        duration_ms = int(float(song.get("interval") or 0) * 1000)
        title = clean_text(song.get("songname") or song.get("title") or song.get("name"), "未命名歌曲")
        artist = ", ".join(clean_text(artist.get("name")) for artist in artists if clean_text(artist.get("name"))) or clean_text(song.get("singername"), "未知歌手")
        album_name = clean_text(album.get("name") or song.get("albumname"), "未知专辑")
        cover = clean_text(song.get("albumpic") or song.get("picurl"))
    minutes, seconds = divmod(int(duration_ms / 1000), 60)
    return {
        "id": item_id,
        "title": title,
        "artist": artist,
        "album": album_name,
        "duration": f"{minutes}:{seconds:02d}" if duration_ms else "--:--",
        "size": "下载时解析",
        "quality": "待解析",
        "source": platform_source(platform),
        "rootSource": "",
        "cover": cover,
        "downloadable": True,
        "needsResolve": True,
    }


def list_netease_playlist_tracks(account: dict, playlist_url: str) -> list[dict]:
    cookies = extract_cookie_dict(account.get("cookies"))
    playlist_id = extract_playlist_id("netease", playlist_url)
    if not playlist_id:
        raise ValueError("缺少网易云歌单 ID")
    headers = {"Referer": f"https://music.163.com/#/playlist?id={playlist_id}", "User-Agent": "Mozilla/5.0"}
    resp = requests.post("https://music.163.com/api/v6/playlist/detail", data={"id": playlist_id}, headers=headers, cookies=cookies, timeout=20)
    resp.raise_for_status()
    playlist = (resp.json().get("playlist") or {})
    track_ids = [item.get("id") for item in (playlist.get("trackIds") or []) if item.get("id")]
    tracks = playlist.get("tracks") or []
    if len(tracks) >= len(track_ids):
        return [preview_song_payload("netease", song, index) for index, song in enumerate(tracks)]
    detailed_tracks = []
    for start in range(0, len(track_ids), 200):
        chunk = track_ids[start:start + 200]
        detail_resp = requests.post(
            "https://music.163.com/api/v3/song/detail",
            data={"c": json.dumps([{"id": song_id} for song_id in chunk], separators=(",", ":"))},
            headers=headers,
            cookies=cookies,
            timeout=20,
        )
        detail_resp.raise_for_status()
        detailed_tracks.extend(detail_resp.json().get("songs") or [])
    return [preview_song_payload("netease", song, index) for index, song in enumerate(detailed_tracks)]


def list_qq_playlist_tracks(account: dict, playlist_url: str) -> list[dict]:
    cookies = extract_cookie_dict(account.get("cookies"))
    playlist_id = extract_playlist_id("qq", playlist_url)
    if not playlist_id:
        raise ValueError("缺少 QQ 音乐歌单 ID")
    resp = requests.get(
        "https://c.y.qq.com/qzone/fcg-bin/fcg_ucc_getcdinfo_byids_cp.fcg",
        params={"disstid": playlist_id, "type": "1", "json": "1", "utf8": "1", "onlysong": "0", "format": "json"},
        headers={"Referer": f"https://y.qq.com/n/ryqq/playlist/{playlist_id}", "User-Agent": "Mozilla/5.0"},
        cookies=cookies,
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    tracks = safe_list = (data.get("cdlist") or [{}])[0].get("songlist") or (data.get("cdlist") or [{}])[0].get("list") or data.get("songlist") or []
    return [preview_song_payload("qq", song, index) for index, song in enumerate(safe_list or tracks)]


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


def music_client_for_platform(platform: str):
    source = platform_source(platform)
    account = ((load_config().get("accounts") or {}).get(platform) or {})
    cookies = clean_text(account.get("cookies"))
    return music_client_for_source(source), cookies


def music_client_init_cfg(sources: list[str] | set[str]) -> dict:
    accounts = load_config().get("accounts") or {}
    source_platforms = {"NeteaseMusicClient": "netease", "QQMusicClient": "qq"}
    init_cfg = {}
    for source in sources:
        platform = source_platforms.get(source)
        cookies = clean_text((accounts.get(platform) or {}).get("cookies")) if platform else ""
        if cookies:
            init_cfg[source] = {
                "default_search_cookies": cookies,
                "default_parse_cookies": cookies,
                "default_download_cookies": cookies,
            }
    return init_cfg


def music_client_for_source(source: str):
    client = musicdl.MusicClient(
        music_sources=[source],
        init_music_clients_cfg=music_client_init_cfg([source]),
    )
    return client.music_clients[source]


def resolve_playlist_track(item_id: str) -> SongInfo:
    cached = PLAYLIST_TRACK_CACHE.get(item_id)
    if not cached:
        return SongInfo()
    source_client, cookies = music_client_for_platform(cached["platform"])
    raw_track = cached["raw"]
    song_info_flac = source_client._parsewiththirdpartapis(search_result=raw_track, request_overrides={})
    lossless_quality_is_sufficient = not bool(cookies)
    song_info = SongInfo(source=source_client.source)
    with suppress(Exception):
        song_info = source_client._parsewithofficialapiv1(
            search_result=raw_track,
            song_info_flac=song_info_flac,
            lossless_quality_is_sufficient=lossless_quality_is_sufficient,
            request_overrides={},
        )
    song_info = song_info if song_info.with_valid_download_url else song_info_flac
    if song_info.with_valid_download_url:
        SEARCH_CACHE[item_id] = song_info
    return song_info


class AudioFormatFilter:
    """Make a musicdl parser continue until it finds an allowed native format."""

    def __init__(self, delegate, allowed_exts: set[str]):
        self.delegate = delegate
        self.allowed_exts = {clean_text(ext).lower().removeprefix(".") for ext in allowed_exts}

    def test(self, *args, **kwargs) -> dict:
        result = self.delegate.test(*args, **kwargs)
        ext = clean_text(result.get("ext")).lower().removeprefix(".")
        if result.get("ok") and ext not in self.allowed_exts:
            result = {**result, "ok": False}
            reasons = list(result.get("reason") or [])
            reasons.append(f"native format {ext or 'unknown'} is not one of {sorted(self.allowed_exts)}")
            result["reason"] = reasons
        return result


def resolve_native_mp3(song: SongInfo) -> SongInfo:
    if clean_text(song.ext).lower().removeprefix(".") == "mp3":
        return SongInfo.fromdict(song.todict())
    raw_search = (song.raw_data or {}).get("search")
    if not isinstance(raw_search, dict) or not raw_search:
        raise RuntimeError(f"《{clean_text(song.song_name, '未命名歌曲')}》缺少原始搜索信息，无法解析原生 MP3")

    source_client = music_client_for_source(song.source)
    parser = getattr(source_client, "_parsewithofficialapiv1", None)
    if not callable(parser):
        raise RuntimeError(f"{song.source} 暂不支持解析原生 MP3")

    # Private parsers normally run under the parse/search decorators. Reproduce the
    # relevant session state here because the Web UI resolves an already cached item.
    source_client.default_headers = source_client.default_parse_headers
    source_client.default_cookies = source_client.default_parse_cookies
    source_client.enable_curl_cffi = source_client.enable_parse_curl_cffi
    source_client._initsession()
    source_client.audio_link_tester = AudioFormatFilter(source_client.audio_link_tester, {"mp3"})
    parser_params = signature(parser).parameters
    parser_kwargs = {"search_result": raw_search, "request_overrides": {}}
    if "song_info_flac" in parser_params:
        parser_kwargs["song_info_flac"] = SongInfo(source=source_client.source)
    if "lossless_quality_is_sufficient" in parser_params:
        parser_kwargs["lossless_quality_is_sufficient"] = False
    native_song = parser(**parser_kwargs)
    if isinstance(native_song, list):
        native_song = next(
            (
                item
                for item in native_song
                if isinstance(item, SongInfo)
                and item.with_valid_download_url
                and clean_text(item.ext).lower().removeprefix(".") == "mp3"
            ),
            SongInfo(source=source_client.source),
        )

    native_ext = clean_text(getattr(native_song, "ext", "")).lower().removeprefix(".")
    if not isinstance(native_song, SongInfo) or not native_song.with_valid_download_url or native_ext != "mp3":
        raise RuntimeError(f"《{clean_text(song.song_name, '未命名歌曲')}》当前没有可用的原生 MP3 下载链接")

    for field_name in ("song_name", "singers", "album", "duration_s", "duration", "lyric", "cover_url", "root_source"):
        if not getattr(native_song, field_name, None):
            setattr(native_song, field_name, getattr(song, field_name, None))
    native_song.work_dir = song.work_dir
    return native_song


def unique_cover_path(audio_path: Path, mime: str) -> Path:
    suffix = ".png" if mime == "image/png" else ".jpg"
    target = audio_path.with_suffix(suffix)
    if not target.exists():
        return target
    counter = 1
    while True:
        candidate = audio_path.with_name(f"{audio_path.stem} ({counter}){suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def save_song_cover_image(song: SongInfo) -> dict | None:
    cover_source = clean_text(song.cover_url)
    if not cover_source:
        return None
    audio_path = Path(song.save_path)
    cover_bytes, mime = SongInfoUtils.loadimagebytesandmime(cover_source)
    cover_path = unique_cover_path(audio_path, mime)
    cover_path.write_bytes(cover_bytes)
    return {
        "type": "cover",
        "name": cover_path.name,
        "path": str(cover_path),
        "mime": mime,
        "song_name": song.song_name,
    }


def song_file_payload(song: SongInfo) -> dict:
    payload = song.todict()
    payload["type"] = "audio"
    payload["path"] = payload.get("_save_path") or payload.get("save_path") or song.save_path
    return payload


def run_download(job_id: str, item_ids: list[str], download_dir: str, output_format: str = "flac") -> None:
    JOBS[job_id].update({"status": "running", "message": "正在准备下载"})
    selected = [SongInfo.fromdict(SEARCH_CACHE[item_id].todict()) for item_id in item_ids if item_id in SEARCH_CACHE]
    preview_ids = [item_id for item_id in item_ids if item_id not in SEARCH_CACHE and item_id in PLAYLIST_TRACK_CACHE]
    if preview_ids:
        JOBS[job_id].update({"message": f"正在解析已选歌单歌曲：0/{len(preview_ids)}"})
        for index, item_id in enumerate(preview_ids, start=1):
            song = resolve_playlist_track(item_id)
            if song.with_valid_download_url:
                selected.append(SongInfo.fromdict(song.todict()))
            JOBS[job_id].update({"message": f"正在解析已选歌单歌曲：{index}/{len(preview_ids)}"})
    if not selected:
        JOBS[job_id].update({"status": "error", "message": "未找到可下载的歌曲，请重新搜索或重新打开歌单"})
        return
    try:
        download_dir = prepare_download_dir(download_dir)
        for song in selected:
            song.work_dir = download_dir
        if output_format == "mp3":
            JOBS[job_id].update({"message": f"正在解析原生 MP3：0/{len(selected)}"})
            native_mp3_songs = []
            for index, song in enumerate(selected, start=1):
                native_song = resolve_native_mp3(song)
                native_song.work_dir = download_dir
                native_mp3_songs.append(native_song)
                JOBS[job_id].update({"message": f"正在解析原生 MP3：{index}/{len(selected)}"})
            selected = native_mp3_songs
        JOBS[job_id].update({"message": f"正在下载 {len(selected)} 首歌曲"})
        sources = sorted({song.source for song in selected if song.source})
        client = musicdl.MusicClient(music_sources=sources, init_music_clients_cfg=music_client_init_cfg(sources))
        downloaded = client.download(selected)
        extra_files = []
        if output_format == "mp3" and downloaded:
            JOBS[job_id].update({"message": f"正在保存封面：0/{len(downloaded)}"})
            for index, song in enumerate(downloaded, start=1):
                with suppress(Exception):
                    if cover_file := save_song_cover_image(song):
                        extra_files.append(cover_file)
                JOBS[job_id].update({"message": f"正在保存封面：{index}/{len(downloaded)}"})
        format_text = "MP3" if output_format == "mp3" else "FLAC"
        files = [song_file_payload(song) for song in downloaded] + extra_files
        JOBS[job_id].update(
            {
                "status": "done",
                "message": f"完成下载 {len(downloaded)} 首歌曲（{format_text}），已保存到 {download_dir}",
                "downloadDir": download_dir,
                "outputFormat": output_format,
                "downloads": [song.todict() for song in downloaded],
                "files": files,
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
                    "config": public_config(config),
                    "defaultSources": DEFAULT_SOURCES,
                    "sources": sorted(MusicClientBuilder.REGISTERED_MODULES.keys()),
                },
            )
            return
        if path == "/api/config":
            response_json(self, HTTPStatus.OK, {"ok": True, "config": public_config(load_config())})
            return
        if path.startswith("/api/jobs/"):
            parts = path.strip("/").split("/")
            if len(parts) == 5 and parts[:2] == ["api", "jobs"] and parts[3] == "files":
                job = JOBS.get(parts[2])
                try:
                    file_index = int(parts[4])
                    files = job.get("files") or job.get("downloads") or []
                    file_item = files[file_index]
                    save_path = Path(file_item.get("path") or file_item.get("_save_path") or file_item.get("save_path"))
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
                response_json(self, HTTPStatus.OK, {"ok": True, "config": public_config(config)})
                return
            if path == "/api/accounts":
                data = read_json(self)
                platform = clean_text(data.get("platform")).lower()
                if platform not in {"qq", "netease"}:
                    response_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": "仅支持 QQ 音乐和网易云音乐"})
                    return
                config = load_config()
                current = (config.get("accounts") or {}).get(platform, {})
                account = {
                    **current,
                    "uid": clean_text(data.get("uid") or current.get("uid")),
                    "uin": clean_text(data.get("uin") or current.get("uin")),
                }
                if "cookies" in data:
                    account["cookies"] = clean_text(data.get("cookies"))
                config = save_config({"accounts": {platform: account}})
                response_json(self, HTTPStatus.OK, {"ok": True, "config": public_config(config)})
                return
            if path == "/api/playlists":
                data = read_json(self)
                platform = clean_text(data.get("platform")).lower()
                if platform not in {"qq", "netease"}:
                    response_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": "仅支持 QQ 音乐和网易云音乐"})
                    return
                account = ((load_config().get("accounts") or {}).get(platform) or {}).copy()
                if data.get("uid"):
                    account["uid"] = data.get("uid")
                if data.get("uin"):
                    account["uin"] = data.get("uin")
                if data.get("cookies"):
                    account["cookies"] = data.get("cookies")
                playlists = list_netease_playlists(account) if platform == "netease" else list_qq_playlists(account)
                response_json(self, HTTPStatus.OK, {"ok": True, "platform": platform, "items": playlists})
                return
            if path == "/api/playlists/tracks":
                data = read_json(self)
                platform = clean_text(data.get("platform")).lower()
                playlist_url = clean_text(data.get("url"))
                if platform not in {"qq", "netease"}:
                    response_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": "仅支持 QQ 音乐和网易云音乐"})
                    return
                if not playlist_url:
                    response_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": "缺少歌单链接"})
                    return
                account = ((load_config().get("accounts") or {}).get(platform) or {})
                items = list_netease_playlist_tracks(account, playlist_url) if platform == "netease" else list_qq_playlist_tracks(account, playlist_url)
                response_json(self, HTTPStatus.OK, {"ok": True, "platform": platform, "items": items, "count": len(items)})
                return
            if path == "/api/download":
                data = read_json(self)
                item_ids = [clean_text(item_id) for item_id in data.get("ids", []) if clean_text(item_id)]
                download_dir = prepare_download_dir(data.get("downloadDir") or load_config().get("downloadDir"))
                requested_format = clean_text(data.get("outputFormat")).lower()
                output_format = "mp3" if requested_format == "mp3" else "flac"
                if not item_ids:
                    response_json(self, HTTPStatus.BAD_REQUEST, {"ok": False, "error": "请选择要下载的歌曲"})
                    return
                job_id = uuid.uuid4().hex
                JOBS[job_id] = {"id": job_id, "status": "queued", "message": "已加入下载队列", "downloadDir": download_dir, "outputFormat": output_format, "total": len(item_ids)}
                EXECUTOR.submit(run_download, job_id, item_ids, download_dir, output_format)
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
