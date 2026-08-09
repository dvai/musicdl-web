from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from musicdl.modules import SongInfo
from web.server import AudioFormatFilter, JOBS, SEARCH_CACHE, resolve_native_mp3, run_download


class FakeAudioLinkTester:
    def test(self, url, **_kwargs):
        ext = url.rsplit(".", 1)[-1]
        return {
            "ok": True,
            "ext": ext,
            "download_url": url,
            "file_size": "1 MB",
            "file_size_bytes": 1024 * 1024,
            "reason": [],
        }


class FakeSourceClient:
    source = "FakeMusicClient"
    default_parse_headers = {"User-Agent": "test"}
    default_parse_cookies = {}
    enable_parse_curl_cffi = False

    def __init__(self):
        self.default_headers = {}
        self.default_cookies = {}
        self.enable_curl_cffi = False
        self.audio_link_tester = FakeAudioLinkTester()

    def _initsession(self):
        self.audio_link_tester = FakeAudioLinkTester()
        return SimpleNamespace()

    def _parsewithofficialapiv1(
        self,
        search_result,
        song_info_flac=None,
        lossless_quality_is_sufficient=True,
        request_overrides=None,
    ):
        for ext in ("flac", "mp3"):
            url = f"https://audio.test/{search_result['id']}.{ext}"
            status = self.audio_link_tester.test(url, request_overrides=request_overrides)
            song = SongInfo(
                source=self.source,
                song_name=search_result["name"],
                identifier=search_result["id"],
                ext=status["ext"],
                download_url=status["download_url"],
                download_url_status=status,
            )
            if song.with_valid_download_url:
                return song
        return SongInfo(source=self.source)


class NativeMP3DownloadTest(unittest.TestCase):
    def test_format_filter_rejects_other_native_formats(self):
        tester = AudioFormatFilter(FakeAudioLinkTester(), {"mp3"})

        flac = tester.test("https://audio.test/song.flac")
        mp3 = tester.test("https://audio.test/song.mp3")

        self.assertFalse(flac["ok"])
        self.assertEqual(flac["ext"], "flac")
        self.assertTrue(mp3["ok"])
        self.assertEqual(mp3["ext"], "mp3")

    def test_resolver_skips_flac_and_returns_native_mp3_url(self):
        original = SongInfo(
            raw_data={"search": {"id": "42", "name": "原生歌曲"}},
            source="FakeMusicClient",
            song_name="原生歌曲",
            singers="歌手",
            ext="flac",
            download_url="https://audio.test/42.flac",
            download_url_status={"ok": True},
        )

        with patch("web.server.music_client_for_source", return_value=FakeSourceClient()):
            resolved = resolve_native_mp3(original)

        self.assertEqual(resolved.ext, "mp3")
        self.assertEqual(resolved.download_url, "https://audio.test/42.mp3")
        self.assertEqual(resolved.singers, "歌手")
        self.assertEqual(original.ext, "flac")

    def test_existing_native_mp3_does_not_resolve_again(self):
        original = SongInfo(
            source="FakeMusicClient",
            song_name="已经是 MP3",
            ext="mp3",
            download_url="https://audio.test/native.mp3",
            download_url_status={"ok": True},
        )

        with patch("web.server.music_client_for_source") as factory:
            resolved = resolve_native_mp3(original)

        factory.assert_not_called()
        self.assertEqual(resolved.download_url, original.download_url)
        self.assertIsNot(resolved, original)

    def test_mp3_job_resolves_before_official_download(self):
        item_id = "native-mp3-test-item"
        job_id = "native-mp3-test-job"
        original = SongInfo(
            raw_data={"search": {"id": "42", "name": "下载测试"}},
            source="FakeMusicClient",
            song_name="下载测试",
            ext="flac",
            download_url="https://audio.test/42.flac",
            download_url_status={"ok": True},
        )
        native = SongInfo(
            raw_data=original.raw_data,
            source=original.source,
            song_name=original.song_name,
            ext="mp3",
            download_url="https://audio.test/42.mp3",
            download_url_status={"ok": True},
        )
        SEARCH_CACHE[item_id] = original
        JOBS[job_id] = {"id": job_id, "status": "queued"}
        received = []

        class FakeMusicClient:
            def __init__(self, **_kwargs):
                pass

            def download(self, songs):
                received.extend(songs)
                return songs

        try:
            with tempfile.TemporaryDirectory() as download_dir:
                with (
                    patch("web.server.resolve_native_mp3", return_value=native) as resolver,
                    patch("web.server.musicdl.MusicClient", FakeMusicClient),
                    patch("web.server.music_client_init_cfg", return_value={}),
                ):
                    run_download(job_id, [item_id], download_dir, "mp3")

            resolver.assert_called_once()
            self.assertEqual([song.ext for song in received], ["mp3"])
            self.assertEqual(JOBS[job_id]["status"], "done")
            self.assertEqual(JOBS[job_id]["downloads"][0]["download_url"], native.download_url)
        finally:
            SEARCH_CACHE.pop(item_id, None)
            JOBS.pop(job_id, None)


if __name__ == "__main__":
    unittest.main()
