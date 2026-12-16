import tempfile
import threading
import subprocess
import re
import unittest
from unittest.mock import patch
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import streams as s


class Transfer(unittest.TestCase):
    @patch.object(s, "STEP", 65536)
    def test_local_http_download_resume_merge_and_hls(self):
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)

            def run(*args):
                subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *args], check=True)

            run(
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=320x240:r=30",
                "-f",
                "lavfi",
                "-i",
                "sine=frequency=440",
                "-t",
                "4",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-c:a",
                "aac",
                str(d / "both.mp4"),
            )
            run("-i", str(d / "both.mp4"), "-an", "-c", "copy", str(d / "v.mp4"))
            run("-i", str(d / "both.mp4"), "-vn", "-c", "copy", str(d / "a.m4a"))
            run(
                "-i",
                str(d / "both.mp4"),
                "-c",
                "copy",
                "-f",
                "hls",
                "-hls_time",
                "1",
                str(d / "local.m3u8"),
            )

            class Handler(BaseHTTPRequestHandler):
                def log_message(self, *args):
                    pass

                def do_GET(self):
                    path = d / Path(self.path).name
                    data = path.read_bytes()
                    rng = self.headers.get("Range")
                    if rng:
                        start, end = map(int, re.findall(r"\d+", rng))
                        self.send_response(206)
                        self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
                        data = data[start : end + 1]
                    else:
                        self.send_response(200)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)

            srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            self.addCleanup(srv.server_close)
            self.addCleanup(srv.shutdown)
            threading.Thread(target=srv.serve_forever, daemon=True).start()

            def track(name, video, audio, fmt):
                f = dict(
                    url=f"http://127.0.0.1:{srv.server_port}/{name}",
                    protocol="http",
                    filesize=(d / name).stat().st_size,
                    format_id=fmt,
                    ext="mp4" if video else "m4a",
                    vcodec="avc1" if video else "none",
                    acodec="mp4a" if audio else "none",
                )
                if video:
                    f.update(width=320, height=240)
                return f

            v = track("v.mp4", True, False, "22")
            a = track("a.m4a", False, True, "140")
            b = track("both.mp4", True, True, "18")
            h = dict(
                b,
                protocol="m3u8_native",
                format_id="99",
                filesize=None,
                url=f"http://127.0.0.1:{srv.server_port}/local.m3u8",
            )
            info = dict(
                url="https://www.youtube.com/watch?v=00000000000",
                title="Fake : test | #2",
                id="local",
                duration=4,
            )
            stop = threading.Event()

            def progress(stage, n, total, speed):
                if n > 0 and speed:
                    stop.set()

            with self.assertRaises(s.Paused):
                s.save(info, v, a, False, d, stop, progress)
            self.assertEqual(s.unfinished(d)[0]["video"], "22")
            stop.clear()
            for x, y, silent in [
                (v, a, False),
                (None, a, False),
                (v, None, True),
                (b, None, False),
                (b, None, True),
                (h, None, False),
            ]:
                saved = s.save(info, x, y, silent, d, stop, lambda *_: None)
                self.assertGreater(saved.stat().st_size, 0)
            assert not list(d.glob(".yt-part-*"))
            with self.assertRaises(FileExistsError):
                s.save(info, v, a, False, d, stop, lambda *_: None)
