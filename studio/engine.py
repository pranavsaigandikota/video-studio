"""What every part of the app shares: folders, ffmpeg, and talking to ComfyUI, which runs the models."""
import http.client
import json
import logging
import os
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

log = logging.getLogger("studio.engine")

ROOT = Path(__file__).resolve().parent.parent
INPUT, OUTPUT, MODELS = ROOT / "input", ROOT / "output", ROOT / "models"
# DramaBox speaks the lines. It sits in this folder, unless an earlier install or DRAMABOX points somewhere else.
OLD_BOX = Path.home() / "Tools" / "dramabox"
BOX = Path(os.environ.get("DRAMABOX") or (OLD_BOX if OLD_BOX.exists() else ROOT / "tools" / "dramabox"))
if (FFMPEG := ROOT / "tools" / "ffmpeg" / "bin").exists():  # put there by the setup
    os.environ["PATH"] = f"{FFMPEG}{os.pathsep}{os.environ.get('PATH', '')}"
COMFY = os.environ.get("COMFY_URL", "http://127.0.0.1:8192").rstrip("/") + "/api"
POLL = 1.5  # seconds between looks at a running render
PATIENCE = 180  # seconds the engine may stay silent before a render is given up. At full load it sometimes answers late.
LOST = 5  # looks in a row at which the engine doesn't know the render, before it counts as lost


class StudioError(RuntimeError):
    """A problem worth showing to the user as it is."""


class Unreachable(StudioError):
    """The engine didn't answer. It may just be busy."""


class Cancelled(StudioError):
    """The user stopped the job, or the heat guard paused it."""
    def __init__(self):
        super().__init__("Cancelled.")


def setting(name):
    """An option from the environment, such as FILMASTIC_FILM_WITH. The app was called Video Studio before, so the old VIDEO_STUDIO_ names still count."""
    return os.environ.get(f"FILMASTIC_{name}") or os.environ.get(f"VIDEO_STUDIO_{name}", "")


def missing_from(names):
    return [n for n in names if not (MODELS / n).exists()]


def media(path):
    """Web address of a finished file. The stamp changes when the file does, so redone parts show up."""
    path = Path(path)
    return "/media/" + path.relative_to(OUTPUT / "studio").as_posix() + f"?v={int(path.stat().st_mtime)}"


def write_json(path, data, **options):
    """Writes a file completely or not at all. Windows refuses to replace a file while something reads it, so that is tried again."""
    path, part = Path(path), Path(f"{path}.part")
    part.write_text(json.dumps(data, **options), encoding="utf-8")
    for n in range(8):
        try:
            part.replace(path)
            return
        except PermissionError:
            if n == 7:
                raise
            time.sleep(0.05 * 2 ** n)


def clean_env(**more):
    """The environment for a program with its own Python: ours must not leak into it."""
    return {**{k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME")}, **more}


NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run(args):
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    if r.returncode:
        raise StudioError(f"{Path(str(args[0])).name} failed: {r.stderr.strip()[-600:]}")
    return r.stdout


def seconds_of(path):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]))


# ---------- ComfyUI ----------

def call(path, payload=None, timeout=60):
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(COMFY + path, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise StudioError(f"ComfyUI rejected the job: {e.read().decode(errors='replace')[:1200]}") from e
    except (OSError, http.client.HTTPException, ValueError) as e:  # refused, reset, timed out, or cut off halfway through the answer
        raise Unreachable("ComfyUI isn't running. Start FilmasticAI again.") from e


def _known(pid):
    """Whether the engine still has this render waiting or running."""
    q = call("/queue")
    return any(item[1] == pid for item in q.get("queue_running", []) + q.get("queue_pending", []))


def render(graph, cancelled=lambda: False):
    """Queues a graph, waits for it, and returns the image files it saved."""
    pid = call("/prompt", {"prompt": graph, "client_id": uuid.uuid4().hex})["prompt_id"]
    heard, lost = time.monotonic(), 0
    while True:
        if cancelled():
            call("/queue", {"delete": [pid]})
            call("/interrupt", {"prompt_id": pid})
            raise Cancelled
        try:
            done = call(f"/history/{pid}").get(pid)
            if done:
                break
            # An engine that was restarted knows nothing about the render, and waiting for it would never end.
            lost = 0 if _known(pid) else lost + 1
            heard = time.monotonic()
        except Unreachable:  # a render takes minutes and isn't thrown away over one late answer
            if time.monotonic() - heard > PATIENCE:
                raise
            log.warning("ComfyUI didn't answer, trying again")
        if lost >= LOST:
            raise StudioError("ComfyUI was restarted during a render. Press Continue to film this part again.")
        time.sleep(POLL)
    status = done.get("status", {})
    if status.get("status_str") != "success":
        for kind, info in status.get("messages", []):
            if kind == "execution_error":
                raise StudioError(f"{info.get('node_type')}: {str(info.get('exception_message', '')).strip()}")
        raise StudioError("The render stopped without an error message.")
    return [
        OUTPUT / i.get("subfolder", "") / i["filename"]
        for out in done.get("outputs", {}).values()
        for i in out.get("images", [])
        if i.get("type") == "output"
    ]


def node(kind, **inputs):
    return {"class_type": kind, "inputs": {k.replace("__", "."): v for k, v in inputs.items()}}


def offers(kind):
    """Whether this version of ComfyUI has a node."""
    try:
        return kind in call(f"/object_info/{kind}", timeout=10)
    except StudioError:
        return False
