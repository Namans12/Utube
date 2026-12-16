"""Package the Windows x64 executable. See packaging/README.md."""

from hashlib import sha256
from importlib.metadata import distribution
from pathlib import Path
import os
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
VENDOR = ROOT / "build" / "vendor"
DIST = ROOT / "dist"
VENDOR.mkdir(parents=True, exist_ok=True)
DIST.mkdir(exist_ok=True)


def acquire(name, url, digest):
    path = VENDOR / name
    if not path.exists():
        urllib.request.urlretrieve(url, path)
    if sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Digest mismatch for {name}")
    return path


def notices():
    prefix = Path(sys.base_prefix)
    docs = [
        ("FFmpeg and ffprobe 8.1.4, LGPL 2.1 or later", VENDOR / "COPYING.LGPLv2.1"),
        ("Node.js 22.22.2", VENDOR / "node.LICENSE"),
        ("CPython " + sys.version.split()[0], prefix / "LICENSE.txt"),
        ("Tcl/Tk", prefix / "tcl" / "tk8.6" / "license.terms"),
    ]
    for pkg in (
        "yt-dlp",
        "yt-dlp-ejs",
        "brotli",
        "certifi",
        "charset-normalizer",
        "idna",
        "pycryptodomex",
        "requests",
        "urllib3",
        "websockets",
        "packaging",
        "pyinstaller",
    ):
        dist = distribution(pkg)
        for file in dist.files or []:
            if ".dist-info/" in str(file) and any(
                x in str(file).lower() for x in ("license", "copying", "notice")
            ):
                docs.append((f"{pkg} {dist.version} / {file.name}", Path(dist.locate_file(file))))
    with (DIST / "THIRD-PARTY-NOTICES.txt").open("w", encoding="utf-8") as out:
        out.write(
            "UTube 1.0.0 for Windows\nThird-party software notices\n"
            "FFmpeg source and build instructions: https://github.com/Namans12/Utube/releases/tag/v1.0.0\n"
            "The FFmpeg command-line programs run as separate processes.\n"
        )
        for name, path in docs:
            out.write(f"\n{'=' * 74}\n{name}\n{'=' * 74}\n\n")
            out.write(path.read_text(encoding="utf-8", errors="replace"))


if __name__ == "__main__":
    if sys.version_info[:2] != (3, 14) or os.name != "nt" or sys.maxsize <= 2**32:
        raise SystemExit("Use 64-bit Python 3.14 on Windows.")
    acquire(
        "node.exe",
        "https://nodejs.org/dist/v22.22.2/win-x64/node.exe",
        "ae1a50511be58e987483fdbc12125407443926d2d394669ade2352776e920dd3",
    )
    acquire(
        "node.LICENSE",
        "https://raw.githubusercontent.com/nodejs/node/v22.22.2/LICENSE",
        "c738ae413cf561f174e34f6961f8ca458aae2369a73640dda6234c629b98bcc4",
    )
    media_source = acquire(
        "ffmpeg-8.1.4.tar.xz",
        "https://ffmpeg.org/releases/ffmpeg-8.1.4.tar.xz",
        "8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac",
    )
    notices()
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--noupx",
        "--name",
        "UTube",
        "--icon",
        "UTube.ico",
        "--version-file",
        "packaging/version.txt",
        "--exclude-module",
        "PIL",
        "--exclude-module",
        "mutagen",
        "--exclude-module",
        "setuptools",
        "--collect-all",
        "yt_dlp_ejs",
        "--collect-submodules",
        "yt_dlp.extractor.youtube",
        "--copy-metadata",
        "yt-dlp",
        "--copy-metadata",
        "yt-dlp-ejs",
    ]
    for asset in (
        "UTube.ico",
        "brand.png",
        "checked.png",
        "unchecked.png",
        "dist/THIRD-PARTY-NOTICES.txt",
    ):
        args.extend(["--add-data", asset + ":."])
    for binary in ("ffmpeg.exe", "ffprobe.exe", "node.exe"):
        args.extend(["--add-binary", "build/vendor/" + binary + ":tools"])
    # Keep unrelated SDKs and other Python installations out of DLL discovery.
    env = os.environ.copy()
    windows = Path(os.environ["SystemRoot"])
    env["PATH"] = os.pathsep.join(
        map(str, (Path(sys.executable).parent, Path(sys.base_prefix), windows / "System32", windows))
    )
    subprocess.run(args + ["--clean", "downloader.pyw"], check=True, env=env)
    with (DIST / "SHA256SUMS.txt").open("w", encoding="ascii") as out:
        for item in [DIST / "UTube.exe", DIST / "THIRD-PARTY-NOTICES.txt", media_source]:
            out.write(f"{sha256(item.read_bytes()).hexdigest()}  {item.name}\n")
