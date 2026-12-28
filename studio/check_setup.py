"""Looks at this computer and says what Video Studio still needs. "Set up Video Studio.bat" gets it.

It only looks. Nothing is installed, downloaded or changed."""
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import checks  # noqa: E402
import engine  # noqa: E402
import scene  # noqa: E402
import swap  # noqa: E402

GOOD, NOTE, BAD = "ok  ", "note", "MISS"


def first_line(*command):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=20, creationflags=engine.NO_WINDOW).stdout.strip().splitlines()[0]
    except (OSError, IndexError, subprocess.SubprocessError):
        return ""


def answers(url):
    try:
        urllib.request.urlopen(url, timeout=3).close()
        return True
    except OSError:
        return False


def graphics_card():
    found = first_line("nvidia-smi", "--query-gpu=name,memory.total,power.limit", "--format=csv,noheader,nounits").split(", ")
    if len(found) < 3:
        return NOTE, "no NVIDIA graphics card found. Video Studio was only tested with one, and the voices need it"
    name, memory, power = found[0], float(found[1]) / 1024, found[2]
    return (GOOD if memory > 15 else NOTE), f"{name}, {memory:.0f} GB, power limit {power} W" + ("" if memory > 15 else ". Only tested with 16 GB, so filming is slower here and may run out of memory")


def disk():
    free = shutil.disk_usage(engine.ROOT).free / 2 ** 30
    return (GOOD if free > 50 else NOTE), f"{free:.0f} GB free" + ("" if free > 50 else ". Films and their raw frames need room, 50 GB is comfortable")


def tools():
    gone = [t for t in ("ffmpeg", "ffprobe") if not shutil.which(t)]
    return (BAD, f"{' and '.join(gone)} not found") if gone else (GOOD, first_line("ffmpeg", "-version").split(" Copyright")[0])


def models(names):
    gone = engine.missing_from(names)
    return (BAD, "missing in models: " + ", ".join(gone)) if gone else (GOOD, f"all {len(names)} files are there")


def film_model():
    if scene.h3_ready():
        return GOOD, "MiniMax H3"
    return NOTE, "LTX-2.5 films the shots, because the MiniMax H3 files aren't there. Its licence doesn't cover the US, the EU, the UK and South Korea"


def language():
    try:
        have = [m["name"] for m in brain.ollama("/tags", timeout=5)["models"]]
    except engine.StudioError:
        return BAD, "Ollama isn't answering. Open it from the Start menu"
    if brain.MODEL not in have:
        return BAD, f"{brain.MODEL} is missing in Ollama"
    writer = next(w for w in brain.WRITERS if w in have)
    return (GOOD if writer == brain.WRITERS[0] else NOTE), f"{writer} writes, {brain.MODEL} checks pictures"


def voices():
    parts = [scene.BOX / p for p in ("db", "env/Scripts/python.exe", "w/dramabox-dit-v1.safetensors", "w/gemma")]
    gone = [str(p) for p in parts if not p.exists()]
    return (BAD, "DramaBox isn't complete: " + ", ".join(gone)) if gone else (GOOD, str(scene.BOX))


def senses():
    gone = [n for n, p in (("tools/ears", checks.EARS), ("tools/eyes", checks.EYES), ("tools/eyes/yunet.onnx", checks.EYES.parent.parent / "yunet.onnx")) if not p.exists()]
    return (NOTE, ", ".join(gone) + " missing, so words or lips won't be checked") if gone else (GOOD, "speech and lip checks are ready")


def comfy():
    python = engine.ROOT / "app" / "ComfyUI_windows_portable" / "python_embeded" / "python.exe"
    if engine_answers := answers(engine.COMFY + "/system_stats"):
        gone = [n for n in ("MiniMaxH3ImageToVideo", "SAM3_Detect", "EmptyFlux2LatentImage") if engine_answers and not engine.offers(n)]
        return (BAD, f"ComfyUI is too old, it doesn't know {', '.join(gone)}") if gone else (GOOD, "running")
    return (GOOD, "installed, not running") if python.exists() else (BAD, "ComfyUI portable isn't in the app folder")


LOOKS = [("Graphics card", graphics_card), ("Free disk space", disk), ("ffmpeg", tools), ("ComfyUI", comfy), ("Film models", lambda: models(scene.NEEDS)),
         ("Filming with", film_model), ("Person swap models", lambda: models(swap.NEEDS)), ("Language models", language), ("Voices", voices), ("Speech and lip checks", senses)]


def main():
    said = [(name, *look()) for name, look in LOOKS]
    for name, state, text in said:
        print(f"{state}  {name}: {text}")
    gone = sum(state == BAD for _, state, _ in said)
    print(f"\n{gone} things are missing. Double-click \"Set up Video Studio.bat\" to get them." if gone else "\nEverything Video Studio needs is there.")
    return 1 if gone else 0


if __name__ == "__main__":
    sys.exit(main())
