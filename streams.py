"""Stream selection and resumable transfers. Windows, Python 3.14."""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import threading
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import yt_dlp
from yt_dlp.networking import Request
from yt_dlp.utils import sanitize_filename

MIB = 1024**2
STEP = 4 * MIB
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
DASH = "—"


TOOLS = Path(sys._MEIPASS) / "tools" if getattr(sys, "frozen", False) else None


def tool(name):
    """The portable build uses only the bundled, version-matched helpers."""
    location = TOOLS / (name + ".exe") if TOOLS else shutil.which(name)
    if not location or not Path(location).is_file():
        raise FileNotFoundError(
            f"Missing {name}. "
            + ("Download a fresh copy of UTube.exe." if TOOLS else "Check your PATH.")
        )
    return str(location)


def youtube_url(text):
    text = text.strip()
    p = urlsplit(text if "://" in text else "https://" + text)
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https"):
        raise ValueError("Paste a YouTube video link.")
    path = p.path.strip("/").split("/")
    if host in ("youtu.be", "www.youtu.be"):
        key = path[0]
    elif host in (
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "youtube-nocookie.com",
        "www.youtube-nocookie.com",
    ):
        if path[0] == "watch":
            key = parse_qs(p.query).get("v", [""])[0]
        elif len(path) > 1 and path[0] in ("shorts", "embed", "live", "v"):
            key = path[1]
        else:
            key = ""
    else:
        raise ValueError("Use a link from youtube.com or youtu.be.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", key):
        raise ValueError("Paste a single video or Short. A channel or playlist alone has no video ID.")
    return "https://www.youtube.com/watch?v=" + key


def clock(n):
    if n is None:
        return DASH
    h, r = divmod(int(n), 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02}:{s:02}" if h else f"{m}:{s:02}"


def size(n):
    if n is None:
        return "Unknown"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if n < 1024 or unit == "TiB":
            return f"{n:.2f} {unit}" if unit == "GiB" else f"{n:.1f} {unit}"
        n /= 1024


def codec(raw):
    if raw == "none":
        return DASH
    name = (raw or "").split(".")[0].lower()
    return {
        "avc1": "H.264",
        "h264": "H.264",
        "av01": "AV1",
        "vp09": "VP9",
        "vp9": "VP9",
        "vp8": "VP8",
        "hev1": "HEVC",
        "hvc1": "HEVC",
        "mp4a": "AAC",
        "aac": "AAC",
        "opus": "Opus",
        "ac-3": "AC-3",
        "ec-3": "E-AC-3",
    }.get(name, name.upper() or "Unknown")


def video(f):
    return f.get("vcodec") != "none" and bool(f.get("vcodec") or f.get("height"))


def audio(f):
    return f.get("acodec") != "none" and (bool(f.get("acodec")) or not video(f))


def direct(f):
    return f["protocol"] in ("http", "https") and bool(f.get("filesize"))


def delivery(f):
    return "HLS" if "m3u8" in f["protocol"] else ("Direct" if direct(f) else "Stream")


def estimate(f, duration):
    return (
        f.get("filesize")
        or f.get("filesize_approx")
        or (int(f["tbr"] * 125 * duration) if f.get("tbr") and duration else None)
    )


def shown_size(f, duration):
    n = estimate(f, duration)
    return ("~" if n and not f.get("filesize") else "") + size(n)


def opts():
    return dict(
        quiet=True,
        no_warnings=True,
        noprogress=True,
        noplaylist=True,
        js_runtimes={"node": {"path": tool("node")}},
        **({"ffmpeg_location": str(TOOLS)} if TOOLS else {}),
        socket_timeout=20,
        retries=5,
        fragment_retries=5,
        concurrent_fragment_downloads=8,
        skip_unavailable_fragments=False,
        continuedl=True,
        windowsfilenames=True,
        color="never",
    )


def inspect_link(text):
    url = youtube_url(text)
    with yt_dlp.YoutubeDL(opts()) as y:
        info = y.extract_info(url, download=False)
    if not info or info.get("live_status") in ("is_live", "is_upcoming", "post_live"):
        raise ValueError("Use a finished video or wait for the replay to become available.")
    rows = [
        f
        for f in info["formats"]
        if f.get("url")
        and not f.get("has_drm")
        and f.get("protocol") in ("http", "https", "m3u8", "m3u8_native", "http_dash_segments")
        and (video(f) or audio(f))
        and f.get("ext") not in ("mhtml", "jpg", "png")
    ]
    if not rows:
        raise ValueError("No supported video or audio formats found.")
    return dict(
        url=url,
        id=info["id"],
        title=info["title"],
        duration=info.get("duration"),
        channel=info.get("channel") or info.get("uploader") or "",
        formats=rows,
    )


def extension(v, a):
    vc = codec(v.get("vcodec")) if v else ""
    ac = codec((a or v).get("acodec")) if a or (v and audio(v)) else ""
    if not v:
        return {"AAC": "m4a", "Opus": "webm", "VORBIS": "webm"}.get(ac, "mka")
    if vc in ("H.264", "HEVC", "AV1") and ac in ("", "AAC"):
        return "mp4"
    if vc in ("VP8", "VP9", "AV1") and ac in ("", "Opus", "VORBIS"):
        return "webm"
    return "mkv"


def filename(info, v, a, silent=False):
    parts = [f for f in (v, a) if f]
    tags = []
    if v:
        tags += [str(v.get("height") or "") + "p", codec(v.get("vcodec"))]
        if silent:
            tags.append("silent")
    if a or (v and audio(v) and not silent):
        tags.append(codec((a or v).get("acodec")))
    tags.append("+".join(f["format_id"] for f in parts))
    label = f"{info['title'][:80]} [{info['id']}] - " + " ".join(tags)
    return sanitize_filename(label, restricted=False).rstrip(" .") + "." + extension(v, a)


class Paused(Exception):
    pass


def check(stop):
    if stop.is_set():
        raise Paused()


def ranges(ydl, f, dest, stop, update):
    total = int(f["filesize"])
    start = dest.stat().st_size if dest.exists() else 0
    if start > total:
        raise ValueError("The saved partial file is longer than the source.")

    abort = threading.Event()

    def fetch(offset, end=None):
        end = min(total, offset + STEP) - 1 if end is None else end
        headers = {
            **(f.get("http_headers") or {}),
            "Range": f"bytes={offset}-{end}",
            "Accept-Encoding": "identity",
        }
        for attempt in range(5):
            check(stop)
            check(abort)
            try:
                with ydl.urlopen(Request(f["url"], headers=headers)) as r:
                    if (
                        r.status != 206
                        or r.headers.get("Content-Range") != f"bytes {offset}-{end}/{total}"
                    ):
                        raise ValueError("Server did not honor the requested byte range.")
                    data = r.read(end - offset + 2)
                    if len(data) != end - offset + 1:
                        raise ValueError("Incomplete chunk")
                    return data
            except Exception as e:
                if attempt == 4 or getattr(e, "status", None) in (403, 404):
                    raise
                stop.wait(1 + 2 * attempt)

    if start:
        offset = max(0, start - 65536)
        with dest.open("rb") as part:
            part.seek(offset)
            if part.read() != fetch(offset, start - 1):
                raise ValueError("The stream has changed. Choose a different save folder to restart.")
    update(start, total, 0)
    began = time.monotonic()
    with dest.open("ab") as out, ThreadPoolExecutor(max_workers=8) as pool:
        if out.tell() != start:
            raise RuntimeError("The partial file changed. Close the other download and try again.")
        try:
            for data in pool.map(fetch, range(start, total, STEP), buffersize=16):
                check(stop)
                out.write(data)
                update(out.tell(), total, (out.tell() - start) / max(0.01, time.monotonic() - began))
        except BaseException:
            abort.set()
            raise
    if dest.stat().st_size != total:
        raise ValueError("Downloaded file size does not match the selected format.")


def transfer(info, f, path, stop, update):
    def hook(d):
        check(stop)
        update(
            d.get("downloaded_bytes") or 0,
            d.get("total_bytes") or d.get("total_bytes_estimate"),
            d.get("speed") or 0,
        )

    with yt_dlp.YoutubeDL({**opts(), "progress_hooks": [hook]}) as y:
        if direct(f):
            ranges(y, f, path, stop, update)
        elif not path.exists():
            data = {
                **f,
                "id": info["id"],
                "title": info["title"],
                "duration": info["duration"],
                "webpage_url": info["url"],
                "extractor_key": "Youtube",
                "extractor": "youtube",
            }
            ok, _ = y.dl(str(path), data)
            if not ok or not path.exists():
                raise RuntimeError("Stream download failed. Try a Direct format.")
    check(stop)


def verify(path, v, has_audio, duration):
    data = json.loads(
        subprocess.check_output(
            [
                tool("ffprobe"),
                "-v",
                "error",
                "-show_entries",
                "stream=codec_type,width,height,codec_name:format=duration",
                "-of",
                "json",
                str(path),
            ],
            creationflags=HIDDEN,
            stderr=subprocess.PIPE,
        )
    )
    streams = {s["codec_type"]: s for s in data["streams"]}
    if ("video" in streams) != bool(v) or ("audio" in streams) != has_audio:
        raise ValueError("The saved file has unexpected tracks.")
    if v and v.get("height") and streams["video"]["height"] != v["height"]:
        raise ValueError("The saved resolution differs from the selection.")
    actual = float(data.get("format", {}).get("duration") or 0)
    if duration and abs(actual - duration) > max(4, duration * 0.001):
        raise ValueError("The saved duration differs from the video duration.")


def unfinished(folder):
    jobs = []
    for path in folder.glob(".yt-part-*/selection.json"):
        try:
            if path.stat().st_size > 32768:
                continue
            job = json.loads(path.read_text(encoding="utf8"))
            job["url"] = youtube_url(job["url"])
            job["bytes"] = sum(p.stat().st_size for p in path.parent.glob("track*") if p.is_file())
            if all(isinstance(job[k], str) for k in ("title", "video", "audio", "output")):
                jobs.append(job)
        except (KeyError, ValueError, OSError, TypeError, AttributeError):
            continue
    return jobs


def save(info, v, a, silent, folder, stop, progress):
    import msvcrt

    if not v and not a:
        raise ValueError("Choose at least one track.")
    for exe in ("ffmpeg", "ffprobe"):
        tool(exe)
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / filename(info, v, a, silent)
    if len(str(final).encode("utf-16-le")) // 2 >= 255:
        shorter = {**info, "title": info["title"][:20]}
        final = folder / filename(shorter, v, a, silent)
        if len(str(final).encode("utf-16-le")) // 2 >= 255:
            raise ValueError("Choose a shorter destination folder path.")
    if final.exists():
        raise FileExistsError(
            f"Already saved as {final.name}. Choose a different folder to save another copy."
        )
    selected = [f for f in (v, a) if f]
    track_ids = [(f["format_id"], f.get("filesize"), f.get("language")) for f in selected]
    key = hashlib.sha256(repr((info["id"], track_ids, silent)).encode()).hexdigest()[:18]
    work = folder / (".yt-part-" + key)
    work.mkdir(exist_ok=True)
    lock = work / "active.lock"
    with lock.open("a+b") as handle:
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise RuntimeError("This selection is already downloading in another window.") from None
        tracks = [work / f"track{i}.{f['ext']}" for i, f in enumerate(selected)]
        required = (
            sum(
                max(
                    0,
                    (estimate(f, info.get("duration")) or 0) * 2
                    - (p.stat().st_size if p.exists() else 0),
                )
                for f, p in zip(selected, tracks)
            )
            + 64 * MIB
        )
        if shutil.disk_usage(folder).free < required:
            raise OSError(f"Need about {size(required)} free for the download and final file.")
        manifest = work / "selection.json"
        manifest.write_text(
            json.dumps(
                dict(
                    url=info["url"],
                    title=info["title"],
                    video=v["format_id"] if v else "",
                    audio=a["format_id"] if a else "",
                    silent=silent,
                    output=final.name,
                )
            ),
            encoding="utf8",
        )
        for i, (f, path) in enumerate(zip(selected, tracks)):
            check(stop)
            kind = ("Video + audio" if audio(f) else "Video") if video(f) else "Audio"
            stage = f"{i + 1}/{len(tracks)}   {kind}   ·   {f['format_id']}"
            progress(stage, 0, estimate(f, info["duration"]), 0)
            transfer(info, f, path, stop, lambda n, total, speed: progress(stage, n, total, speed))
        check(stop)
        progress("Saving and verifying tracks", 0, None, 0)
        with tempfile.TemporaryDirectory(dir=work) as tmp:
            output = Path(tmp) / ("output" + final.suffix)
            cmd = [tool("ffmpeg"), "-nostdin", "-v", "error", "-xerror", "-n"]
            for path in tracks:
                cmd.extend(["-i", str(path)])
            if v:
                cmd.extend(["-map", "0:v:0"])
            if not silent:
                cmd.extend(["-map", "1:a:0" if v and a else "0:a:0"])
            cmd.extend(["-c", "copy", "-metadata", "title=" + info["title"]])
            if final.suffix in (".mp4", ".m4a"):
                cmd.extend(["-movflags", "+faststart"])
            cmd.append(str(output))
            proc = subprocess.run(cmd, stderr=subprocess.PIPE, creationflags=HIDDEN)
            if proc.returncode:
                raise RuntimeError(
                    proc.stderr.decode(errors="replace")[-450:] or "FFmpeg could not save the file."
                )
            verify(output, v, not silent, info.get("duration"))
            check(stop)
            output.rename(final)
        try:
            for path in tracks:
                path.unlink(missing_ok=True)
            manifest.unlink(missing_ok=True)
        except OSError:
            pass
    try:
        lock.unlink()
        work.rmdir()
    except OSError:
        pass
    return final
