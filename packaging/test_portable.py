"""Run the standalone build in an empty directory without the developer PATH."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

with tempfile.TemporaryDirectory(prefix="UTube smoke ") as tmp:
    folder = Path(tmp)
    exe = folder / "UTube.exe"
    shutil.copyfile("dist/UTube.exe", exe)
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join([str(Path(env["SYSTEMROOT"]) / "System32"), env["SYSTEMROOT"]])
    env["LOCALAPPDATA"] = env["USERPROFILE"] = tmp
    for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV"):
        env.pop(key, None)
    result = subprocess.run([str(exe), "--self-test", *sys.argv[1:]], cwd=tmp, env=env, timeout=120)
    report = (folder / "Utube" / "self-test.txt").read_text(encoding="utf-8")
    print(report)
    result.check_returncode()
    if not report.endswith("PASS"):
        raise SystemExit(1)
