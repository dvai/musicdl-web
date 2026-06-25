import tempfile
import unittest
from pathlib import Path

from musicdl.modules import SongInfo, SongInfoUtils


class SongInfoSavePathTest(unittest.TestCase):
    def test_save_path_uses_song_name_without_identifier_suffix(self):
        with tempfile.TemporaryDirectory() as work_dir:
            song = SongInfo(work_dir=work_dir, song_name="千古", identifier="003HBeLJ1q4Pao", ext="mp3")

            self.assertEqual(Path(song.save_path).name, "千古.mp3")

    def test_sidecar_lyrics_follow_clean_audio_basename(self):
        with tempfile.TemporaryDirectory() as work_dir:
            audio_path = Path(work_dir) / "千古.mp3"
            audio_path.write_bytes(b"placeholder")

            SongInfoUtils.savelrctofile(audio_path, "[00:00.00]千古", overwrite=False)

            self.assertTrue((Path(work_dir) / "千古.lrc").exists())
            self.assertFalse((Path(work_dir) / "千古 - 003HBeLJ1q4Pao.lrc").exists())


if __name__ == "__main__":
    unittest.main()
