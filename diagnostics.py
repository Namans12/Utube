"""Optional portable-build smoke test. No queue changes or video downloads."""

import json
import subprocess
import tempfile
import traceback
import wave
from pathlib import Path

import streams as s
from picker import DATA


def check(root, manager, args):
    lines = []
    DATA.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            ui = manager(root, folder)
            root.update_idletasks()
            root.after_cancel(ui.timer)
            lines.append("Queue and Tk loaded")

            def run(name, *options):
                return subprocess.check_output(
                    [s.tool(name), *options],
                    text=True,
                    creationflags=s.HIDDEN,
                    stderr=subprocess.STDOUT,
                    timeout=30,
                ).strip()

            lines.append("Node " + run("node", "--version"))
            wav = folder / "check.wav"
            out = folder / "check.mkv"
            with wave.open(str(wav), "wb") as snd:
                snd.setparams((1, 2, 8000, 0, "NONE", ""))
                snd.writeframes(bytes(16000))
            run("ffmpeg", "-nostdin", "-v", "error", "-i", str(wav), "-c", "copy", str(out))
            result = run(
                "ffprobe", "-v", "error", "-show_entries", "stream=codec_name", "-of", "json", str(out)
            )
            if json.loads(result)["streams"][0]["codec_name"] != "pcm_s16le":
                raise RuntimeError("Audio verification failed")
            lines.append("FFmpeg stream copy and ffprobe passed")
            if args:
                info = s.inspect_link(args[0])
                lines.append(f"YouTube metadata loaded, {len(info['formats'])} formats")
        lines.append("PASS")
        return 0
    except Exception:
        lines.append(traceback.format_exc())
        return 1
    finally:
        (DATA / "self-test.txt").write_text("\n".join(lines), encoding="utf-8")
        root.destroy()
