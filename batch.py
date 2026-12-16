"""Queue persistence and quality selection. Only canonical links are stored."""

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

import streams as s

DEFAULT_PROFILE = "Up to 1080p"
PROFILES = (
    "Best available",
    "Up to 2160p",
    "Up to 1440p",
    DEFAULT_PROFILE,
    "Up to 720p",
    "Up to 480p",
    "Up to 360p",
    "Audio only",
)
ACTIVE = ("Checking", "Downloading")


@dataclass
class Job:
    url: str
    title: str
    folder: str
    profile: str = DEFAULT_PROFILE
    state: str = "Queued"
    exact: dict | None = None
    detail: str = ""
    output: str = ""
    estimate: int | None = None

    @property
    def key(self):
        return self.url.rsplit("=", 1)[-1]

    def reset(self, profile):
        self.profile, self.exact, self.detail, self.estimate = profile, None, "", None
        self.state, self.output = "Queued", ""

    def pin(self, info, v, a, silent):
        self.title = info["title"]
        self.exact = dict(
            video=v["format_id"] if v else "",
            audio=a["format_id"] if a else "",
            silent=silent,
            language=(a or v).get("language"),
            codecs=[f.get(key) for f, key in ((v, "vcodec"), (a or v, "acodec")) if f],
            height=v.get("height") if v else None,
        )
        self.profile = description(v, a, silent)
        sizes = [s.estimate(f, info.get("duration")) for f in (v, a) if f]
        self.estimate = sum(sizes) if all(sizes) else None


def description(v, a, silent):
    labels = []
    if v:
        labels.append(f"{v.get('height') or '?'}p {s.codec(v.get('vcodec'))}")
    if not silent:
        labels.append(s.codec((a or v).get("acodec")))
    ids = "+".join(x["format_id"] for x in (v, a) if x)
    return " + ".join(labels) + f" ({ids})"


def choose(info, job):
    rows = info["formats"]
    if job.exact:
        pin = job.exact
        by_id = {f["format_id"]: f for f in rows}
        v, a = by_id.get(pin["video"]), by_id.get(pin["audio"])
        if (
            bool(v) != bool(pin["video"])
            or bool(a) != bool(pin["audio"])
            or not (v or a)
            or (v and v.get("height") != pin["height"])
            or (a or v).get("language") != pin["language"]
            or [f.get(k) for f, k in ((v, "vcodec"), (a or v, "acodec")) if f] != pin["codecs"]
        ):
            raise ValueError("Selected track changed or disappeared. Choose formats again.")
        if v and (not s.video(v) or (not pin["silent"] and not a and not s.audio(v))):
            raise ValueError("Selected video no longer includes the requested tracks.")
        if a and (not s.audio(a) or s.video(a)):
            raise ValueError("Selected audio track is no longer available.")
        return v, a, pin["silent"]
    audio = [f for f in rows if s.audio(f) and not s.video(f)]
    if job.profile == "Audio only":
        if not audio:
            raise ValueError("No separate audio track available.")
        return None, max(audio, key=audio_rank), False
    ceiling = int(job.profile.split()[2][:-1]) if job.profile.startswith("Up to ") else float("inf")
    videos = [
        f
        for f in rows
        if s.video(f)
        and (audio or s.audio(f))
        and 0 < min(f.get("width") or float("inf"), f.get("height") or float("inf")) <= ceiling
    ]
    if not videos:
        raise ValueError("No matching video with sound. Choose formats or raise the quality limit.")
    v = max(
        videos,
        key=lambda f: (
            min(f.get("width") or 0, f.get("height") or 0),
            f.get("fps") or 0,
            s.direct(f),
            s.codec(f.get("vcodec")) == "H.264",
            f.get("tbr") or 0,
        ),
    )
    if s.audio(v):
        return v, None, False
    preferred = "Opus" if s.codec(v.get("vcodec")) == "VP9" else "AAC"
    a = max(
        audio,
        key=lambda f: (
            f.get("language_preference") or 0,
            s.direct(f),
            s.codec(f.get("acodec")) == preferred,
            f.get("abr") or 0,
        ),
    )
    return v, a, False


def audio_rank(f):
    return (f.get("language_preference") or 0, s.direct(f), f.get("abr") or 0)


def parse_link(text, expand_watch):
    p = urlsplit(text if "://" in text else "https://" + text)
    playlist = parse_qs(p.query).get("list", [""])[0]
    if p.path.rstrip("/") == "/playlist" or (expand_watch and playlist):
        if (
            p.scheme not in ("http", "https")
            or p.hostname
            not in ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be")
            or not re.fullmatch(r"[A-Za-z0-9_-]{2,160}", playlist)
        ):
            raise ValueError("Invalid YouTube playlist link.")
        if playlist.startswith("RD"):
            raise ValueError(
                "Auto-generated mixes have no fixed end. Use a saved playlist or individual links."
            )
        return "https://www.youtube.com/playlist?list=" + playlist, True
    return s.youtube_url(text), False


def video_title(url):
    """Use YouTube's small public metadata response. Failure doesn't block a download."""
    try:
        query = urlencode({"url": s.youtube_url(url), "format": "json"})
        with urlopen("https://www.youtube.com/oembed?" + query, timeout=5) as response:
            return json.load(response).get("title")
    except (OSError, ValueError, AttributeError):
        return None


def expand(text, expand_watch, stop, emit):
    """Stream flat playlist records. Invalid input never discards valid siblings."""
    seen = set()
    for raw in re.split(r"[\s,;]+", text.strip()):
        s.check(stop)
        if not raw:
            continue
        try:
            url, playlist = parse_link(raw.strip('<>"'), expand_watch)
            if url in seen:
                emit("duplicate", None)
                continue
            seen.add(url)
            if not playlist:
                emit("item", (url, url.rsplit("=", 1)[-1]))
                title = video_title(url)
                if title:
                    emit("title", (url.rsplit("=", 1)[-1], title))
                continue
            opts = dict(
                s.opts(),
                noplaylist=False,
                extract_flat="in_playlist",
                lazy_playlist=True,
                ignoreerrors=False,
            )
            with s.yt_dlp.YoutubeDL(opts) as y:
                count = 0
                result = y.extract_info(url, download=False)
                for entry in (result or {}).get("entries") or ():
                    s.check(stop)
                    key = (entry or {}).get("id", "")
                    if (
                        not re.fullmatch(r"[A-Za-z0-9_-]{11}", key or "")
                        or entry.get("availability") in ("private", "premium_only", "subscriber_only")
                        or entry.get("title") in ("[Private video]", "[Deleted video]")
                    ):
                        emit("skipped", "Private, deleted or unavailable playlist entry")
                        continue
                    count += 1
                    emit("item", (s.youtube_url("youtu.be/" + key), entry.get("title") or key))
                if not count:
                    emit("skipped", "Playlist empty or unavailable.")
        except s.Paused:
            raise
        except Exception as exc:
            emit("skipped", clean_error(exc))


def clean_error(exc):
    return re.sub(r"https?://\S+", "[link]", str(exc)).strip()[:500] or type(exc).__name__


def load(path):
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise ValueError("Unrecognized queue file version.")
    jobs = [Job(**x) for x in data["jobs"]]
    if len({j.key for j in jobs}) != len(jobs):
        raise ValueError("Duplicate entries in saved queue.")
    for job in jobs:
        if s.youtube_url(job.url) != job.url or not Path(job.folder).is_absolute():
            raise ValueError("Invalid saved URL or folder.")
        if job.state in ACTIVE:
            job.state, job.detail = "Paused", "Interrupted. Select Resume to continue."
    return jobs


def persist(path, jobs):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump({"version": 1, "jobs": [asdict(j) for j in jobs]}, f, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def fetch(job, stop, emit):
    """Resolve short-lived media URLs at the front of the queue."""
    for attempt in range(2):
        try:
            s.check(stop)
            info = s.inspect_link(job.url)
            s.check(stop)
            if info["id"] != job.key:
                raise ValueError("Unexpected video ID.")
            v, a, silent = choose(info, job)
            job.pin(info, v, a, silent)
            emit("resolved", job)

            def progress(*args):
                emit("progress", args)

            return s.save(info, v, a, silent, Path(job.folder), stop, progress)
        except Exception as exc:
            s.check(stop)
            if attempt or not re.search(r"\b(403|410)\b", str(exc)):
                raise
            emit("refresh", None)
