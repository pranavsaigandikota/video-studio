"""Closes Video Studio without cutting the graphics card off in the middle of its work.

Force-stopping the video engine at full load made the NVIDIA driver log an error both times it happened. So: ask the running
video to stop, wait until the engine is idle, let it empty the card's memory, and only then close the two programs.
"""
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

APP, ENGINE = "http://127.0.0.1:8191", "http://127.0.0.1:8192"


def talk(url, body=None, wait=5):
    head = {"Content-Type": "application/json", "Origin": APP} if url.startswith(APP) else {"Content-Type": "application/json"}
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=head)
    try:
        with urllib.request.urlopen(req, timeout=wait) as r:
            text = r.read()
            return json.loads(text) if text.strip() else {}
    except (OSError, ValueError):
        return None


def shell(command):
    return subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True, text=True).stdout.strip()


def closing(folder):
    """The command that closes the two programs started from this folder, whatever the folder is called, and no others."""
    here = str(folder).replace("'", "''")
    return (f"$here = '{here}\\'; Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object {{ $_.CommandLine -and "
            "$_.CommandLine.IndexOf($here, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and $_.CommandLine -match ' server\\.py| ComfyUI.main\\.py' } | "
            "ForEach-Object { Stop-Process -Id $_.ProcessId -Force; 'Closed ' + $_.ProcessId }")


state = talk(APP + "/api/state") or {"jobs": []}
for job in sorted(state["jobs"], key=lambda j: j["state"] == "working"):  # the waiting ones first, so none of them starts
    if job["state"] in ("waiting", "working"):
        talk(f"{APP}/api/job/{job['id']}/cancel", {})
        print("Stopping:", job["title"])
talk(ENGINE + "/queue", {"clear": True})
talk(ENGINE + "/interrupt", {})
for _ in range(120):  # a step that is running is always finished first
    q = talk(ENGINE + "/queue")
    if q is None or not (q["queue_running"] or q["queue_pending"]):
        break
    time.sleep(2)
else:
    sys.exit("The video engine is still busy. Nothing was closed. Try again in a minute.")
talk(ENGINE + "/free", {"unload_models": True, "free_memory": True})
time.sleep(5)
closed = shell(closing(Path(__file__).resolve().parent.parent))
print(closed or "Nothing was running.")
print("Video Studio is closed. Press Continue on a stopped video next time to carry on." if closed or not state["jobs"] else "Close the two Video Studio windows yourself.")
