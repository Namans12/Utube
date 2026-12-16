import tempfile
import time
import runpy
import ctypes
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import patch
import batch
from pathlib import Path


class QueueUI(unittest.TestCase):
    def test_quality_selection_remains_legible_while_focused(self):
        g = runpy.run_path("downloader.pyw")
        with tempfile.TemporaryDirectory() as tmp:
            root = tk.Tk()
            root.attributes("-alpha", 0)
            app = g["Manager"](root, Path(tmp))
            try:
                root.update()
                box = app.quality
                self.assertEqual(box.get(), "Up to 1080p")
                self.assertEqual(
                    box["values"],
                    (
                        "Best available",
                        "Up to 2160p",
                        "Up to 1440p",
                        "Up to 1080p",
                        "Up to 720p",
                        "Up to 480p",
                        "Up to 360p",
                        "Audio only",
                    ),
                )
                style = ttk.Style(root)
                state = ("readonly", "focus")
                for index, value in enumerate(box["values"]):
                    box.tk.call("ttk::combobox::SelectEntry", box._w, index)
                    root.update()
                    self.assertEqual(app.profile.get(), value)
                    self.assertEqual(box.get(), value)
                for fg, bg in (
                    ("foreground", "fieldbackground"),
                    ("selectforeground", "selectbackground"),
                ):
                    self.assertNotEqual(
                        style.lookup("TCombobox", fg, state), style.lookup("TCombobox", bg, state)
                    )
            finally:
                app.close()

    @patch.object(batch, "video_title", return_value="Example")
    @patch.object(batch, "fetch")
    def test_import_edit_reorder_and_continue_after_error(self, mock_fetch, mock_title):
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        g = runpy.run_path("downloader.pyw")
        with tempfile.TemporaryDirectory() as tmp:
            root = tk.Tk()
            self.addCleanup(lambda: root.destroy() if root.tk.call("info", "commands", ".") else None)
            root.attributes("-alpha", 0)
            app = g["Manager"](root, Path(tmp))
            root.update()
            self.assertGreater(app.tree.winfo_height(), 90)
            app.text.insert(
                "1.0",
                "https://youtu.be/00000000000\nhttps://youtu.be/11111111111\nhttps://youtu.be/22222222222\nhttps://youtube.com/watch?v=11111111111",
            )
            app.import_links()

            def wait(cond):
                end = time.time() + 8
                while cond() and time.time() < end:
                    root.update()
                    time.sleep(0.02)
                assert not cond()

            wait(lambda: app.importing)
            self.assertEqual(len(app.jobs), 3)
            self.assertEqual(app.duplicates, 1)
            app.tree.selection_set("11111111111")
            app.profile.set("Up to 720p")
            app.set_quality()
            app.move(-1)
            assert app.jobs[0].profile == "Up to 720p"

            def fake(job, stop, emit):
                if job.key == "00000000000":
                    raise ValueError("unavailable")
                emit("resolved", job)
                emit("progress", ("Stage", 25, 100, 25))
                return Path("batch.py")

            mock_fetch.side_effect = fake
            app.toggle()
            wait(lambda: app.running)
            assert [j.state for j in app.jobs] == ["Done", "Failed", "Done"]
            app.clear()
            assert len(app.jobs) == 1
            app.tree.selection_set("00000000000")
            app.retry()

            def blocked(job, stop, emit):
                if stop.wait(3):
                    raise batch.s.Paused()
                raise AssertionError("Expected pause")

            mock_fetch.side_effect = blocked
            app.toggle()
            app.toggle()
            wait(lambda: app.active is not None)
            self.assertEqual(app.jobs[0].state, "Paused")
            mock_fetch.side_effect = lambda *_: Path("batch.py")
            app.toggle()
            wait(lambda: app.running)
            self.assertEqual(batch.load(app.path)[0].state, "Done")
            app.close()
