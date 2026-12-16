# Building UTube for Windows x64

The media tools are standalone command line programs compiled from unmodified [FFmpeg 8.1.4](https://ffmpeg.org/releases/ffmpeg-8.1.4.tar.xz) source under LGPL 2.1 or later. The matching source archive is also attached to the release. The configure options and compiler commands are in [build-media.sh](build-media.sh). They enable stream copying and probing for the formats UTube uses and disable network access within FFmpeg. UTube itself handles network transfers.

1. Run **Build Windows media tools** under GitHub Actions, or run `bash packaging/build-media.sh` with the tools listed in the script on Ubuntu. Use LF line endings. Copy the artifact's ffmpeg.exe, ffprobe.exe and COPYING.LGPLv2.1 into `build/vendor` in the Windows checkout.
2. On Windows, install Python 3.14 x64 including Tk, then run `setup.cmd`. For development tests, ensure full FFmpeg, ffprobe and Node.js are on PATH.
3. In PowerShell at the repository root, run the following commands. Version 1.0.0 was built with CPython 3.14.6, yt-dlp 2026.12.14.235905.dev0 and PyInstaller 6.22.3.

```powershell
.\.venv\Scripts\python.exe -m pip install "pyinstaller==6.22.3" "yt-dlp[default]==2026.12.14.235905.dev0"
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe packaging\build.py
.\.venv\Scripts\python.exe packaging\test_portable.py
```

The build downloads a pinned Node.js Windows binary, its notices and the FFmpeg source tarball, checking SHA-256 digests before packaging. Artwork is checked in. To regenerate it, install Pillow in the build environment and run `packaging/icon.py`. The executable does not require Pillow.

The smoke test copies just the EXE to a temporary folder with an isolated user profile and a PATH containing only Windows directories. It creates the queue window without showing it, starts Node, copies a generated audio stream through FFmpeg and checks it using ffprobe. Pass a public video URL as an optional argument for an online metadata test.

Publish UTube.exe, THIRD-PARTY-NOTICES.txt and SHA256SUMS.txt from dist along with build/vendor/ffmpeg-8.1.4.tar.xz. The **Verify portable Windows release** workflow tests the uploaded executable using an independently supplied SHA-256 digest. If updating the release version, update the version resource and notice links before building.
