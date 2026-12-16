import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import batch
import streams as s

KEY = "00000000000"
URL = "https://www.youtube.com/watch?v=" + KEY
PLAYLIST = "https://www.youtube.com/playlist?list=PLtesting123456"


def formats():
    base = dict(protocol="https", filesize=600, fps=30, acodec="none", vcodec="avc1", ext="mp4")
    return [
        dict(base, format_id="high", width=3840, height=2160),
        dict(base, format_id="low", width=1280, height=720),
        dict(base, format_id="short", width=1080, height=1920),
        dict(base, format_id="audio", vcodec="none", acodec="mp4a", ext="m4a", abr=128),
    ]


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.job = batch.Job(URL, "Test", self.tmp.name)
        self.info = dict(formats=formats(), url=URL, title="Test", id=KEY, duration=120)
        self.stop = threading.Event()

    def test_accepts_video_playlist_short_and_mixed_url(self):
        mixed = URL + "&list=PLtesting123456"
        self.assertEqual(batch.parse_link(mixed, False), (URL, False))
        self.assertEqual(batch.parse_link(mixed, True), (PLAYLIST, True))
        self.assertEqual(batch.parse_link(PLAYLIST, False), (PLAYLIST, True))
        self.assertEqual(s.youtube_url("youtu.be/" + KEY + "?si=ignore"), URL)
        self.assertEqual(s.youtube_url("youtube.com/shorts/" + KEY), URL)
        for invalid in [
            "https://notyoutube.com/watch?v=" + KEY,
            "file:///bad",
            "youtube.com/playlist?list=RDinfinite",
        ]:
            with self.assertRaises(ValueError):
                batch.parse_link(invalid, True)

    @patch("batch.video_title", return_value=None)
    @patch("batch.s.yt_dlp.YoutubeDL")
    def test_playlist_and_bad_input(self, ydl, title):
        ydl.return_value.__enter__.return_value.extract_info.return_value = {
            "entries": [
                None,
                dict(id=KEY, availability="private"),
                dict(id="11111111111", title="Example"),
            ]
        }
        out = []
        batch.expand(
            "invalid\n" + PLAYLIST + " " + URL + ", " + URL, False, self.stop, lambda *v: out.append(v)
        )
        self.assertEqual([e[1][1] for e in out if e[0] == "item"], ["Example", KEY])
        self.assertEqual(sum(e[0] == "skipped" for e in out), 3)

    def test_vertical_and_quality_limit(self):
        v, a, silent = batch.choose(self.info, self.job)
        self.assertEqual((v["format_id"], a["format_id"], silent), ("short", "audio", False))
        self.job.reset("Up to 720p")
        self.assertEqual(batch.choose(self.info, self.job)[0]["format_id"], "low")
        self.job.reset("Up to 360p")
        with self.assertRaises(ValueError):
            batch.choose(self.info, self.job)
        self.job.reset("Best available")
        self.assertEqual(batch.choose(self.info, self.job)[0]["format_id"], "high")

    def test_audio_and_combined(self):
        self.job.reset("Audio only")
        self.assertIsNone(batch.choose(self.info, self.job)[0])
        self.job.reset("Best available")
        self.info["formats"][0]["acodec"] = "mp4a"
        self.assertIsNone(batch.choose(self.info, self.job)[1])

    def test_disappearing_format_and_changed_language(self):
        self.job.pin(self.info, *batch.choose(self.info, self.job))
        self.info["formats"][-1]["language"] = "es"
        with self.assertRaises(ValueError):
            batch.choose(self.info, self.job)
        self.info["formats"].pop()
        with self.assertRaises(ValueError):
            batch.choose(self.info, self.job)

    def test_queue_restores_after_interruption_without_stream_urls(self):
        dest = Path(self.tmp.name) / "queue.json"
        self.info["formats"][2]["url"] = "https://example.com/secret"
        self.job.pin(self.info, *batch.choose(self.info, self.job))
        self.job.state = "Downloading"
        batch.persist(dest, [self.job])
        self.assertNotIn("secret", dest.read_text())
        loaded = batch.load(dest)[0]
        self.assertEqual(loaded.state, "Paused")
        self.assertEqual(loaded.exact, self.job.exact)
        with patch.object(os, "fsync", side_effect=OSError("full")):
            with self.assertRaises(OSError):
                batch.persist(dest, [])
        self.assertEqual(len(batch.load(dest)), 1)
        dest.write_text("{")
        with self.assertRaises(json.JSONDecodeError):
            batch.load(dest)
        self.assertEqual(dest.read_text(), "{")

    def test_refresh_expired_url(self):
        with (
            patch.object(s, "inspect_link", return_value=self.info) as inspect,
            patch.object(s, "save", side_effect=[RuntimeError("HTTP 403"), Path("ok")]),
        ):
            self.assertEqual(batch.fetch(self.job, self.stop, lambda *_: None), Path("ok"))
            self.assertEqual(inspect.call_count, 2)

    def test_range_failures_do_not_count_as_user_pause(self):
        y = MagicMock()
        exc = RuntimeError("403")
        exc.status = 403
        y.urlopen.side_effect = exc
        fmt = dict(filesize=100, url="https://example.com/media")
        with self.assertRaisesRegex(RuntimeError, "403"):
            s.ranges(y, fmt, Path(self.tmp.name) / "partial", self.stop, lambda *_: None)
        self.assertFalse(self.stop.is_set())


if __name__ == "__main__":
    unittest.main()
