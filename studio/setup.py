"""Puts everything Video Studio needs in its own folder: ComfyUI, ffmpeg, the models, the voices and the checks.

"Set up Video Studio.bat" runs this. It can be stopped at any time: the next run skips what is there and carries on with half
finished downloads. files.json says where every file comes from, at a fixed version and with its checksum. Nothing is installed
outside this folder, except Ollama and its models, and the small speech recogniser in the user's Hugging Face cache."""
import argparse
import getpass
import hashlib
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import brain  # noqa: E402
import engine  # noqa: E402

ROOT, TOOLS, DOWNLOADS = engine.ROOT, engine.ROOT / "tools", engine.ROOT / "downloads"
COMFY = ROOT / "app" / "ComfyUI_windows_portable"
BOX_CODE = "https://github.com/resemble-ai/DramaBox/archive/b6120855f60c22c4a795a3e6e1f3abc4f13c0d55.zip"
TRIES, BLOCK = 6, 1 << 20
FOLDERS = ("checkpoints", "clip_vision", "diffusion_models", "latent_upscale_models", "loras", "text_encoders", "vae")


class Stop(Exception):
    """Something the user has to do or decide first."""


class NeedsAccess(Stop):
    pass


def ask(question, default, yes):
    """A yes or no question. With --yes, or without anybody at the keyboard, the default counts."""
    if yes is not None or not sys.stdin.isatty():
        return default if yes is None else yes
    said = input(f"{question} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    return default if not said else said.startswith("y")


# ---------- the graphics card ----------

def graphics_card():
    """(maker, name, memory in GB, whether it needs the build for older cards). No card is turned away."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,compute_cap", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20)
        name, memory, level = max((line.split(", ") for line in out.stdout.strip().splitlines()), key=lambda c: float(c[1]))
        return "nvidia", name, float(memory) / 1024, float(level) < 7
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_VideoController).Name"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        out = ""
    names = [n.strip() for n in out.splitlines() if n.strip()]
    for maker, mark in (("amd", r"\b(?:AMD|Radeon)\b"), ("intel", r"\bIntel\b.*\bArc\b")):
        if found := next((n for n in names if re.search(mark, n, re.I)), None):
            return maker, found, None, False
    return "nvidia", ", ".join(names) or "no graphics card", None, False


def about_the_card(maker, memory):
    if maker != "nvidia" or memory is None:
        return ("Setup goes on, but expect gaps: the voices need an NVIDIA card, and nobody has tried the films on this one yet. "
                "Please tell us how it goes: https://github.com/pranavsaigandikota/video-studio/issues")
    if memory < 15:
        return "Video Studio was only tested with 16 GB. ComfyUI moves what doesn't fit to normal memory, so filming takes longer and may run out."
    return ""


def writer_for(memory):
    """The best script writer that is reasonable for the card."""
    return brain.WRITERS[0 if (memory or 0) > 15 else 1 if (memory or 0) > 10 else 2]


# ---------- downloading ----------

def checksum(path, listed):
    if "sha256" in listed:
        h = hashlib.sha256()
        wanted = listed["sha256"]
    else:  # Hugging Face lists small files by their git hash
        h = hashlib.sha1(f"blob {path.stat().st_size}\0".encode())
        wanted = listed["git_sha1"]
    with open(path, "rb") as f:
        while block := f.read(BLOCK * 8):
            h.update(block)
    return h.hexdigest() == wanted


def request(url, token=None, start=0, method="GET"):
    req = urllib.request.Request(url, method=method, headers={"User-Agent": "video-studio-setup", **({"Range": f"bytes={start}-"} if start else {})})
    if token and url.startswith("https://huggingface.co/"):
        req.add_unredirected_header("Authorization", f"Bearer {token}")  # never passed on to the storage server it points to
    return req


def progress(name, done, size, began, had):
    speed = (done - had) / max(time.monotonic() - began, 0.1)
    left = (size - done) / speed / 60 if speed > 1 else 0
    print(f"\r  {name[:48]:48} {done / 1e9:6.2f} of {size / 1e9:.2f} GB, {speed / 1e6:5.1f} MB/s, {left:4.0f} min left ", end="", flush=True)


def download(listed, token=None, pause=5):
    """Gets one file, carrying on where an earlier try stopped. It only gets its real name once its checksum is right."""
    path, size = ROOT / listed["to"], listed["size"]
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    for n in range(1, TRIES + 1):
        had = part.stat().st_size if part.exists() else 0
        try:
            if had < size:
                with urllib.request.urlopen(request(listed["url"], token, had), timeout=60) as r:
                    if had and r.status != 206:  # the server starts over
                        had = 0
                    began, shown, done = time.monotonic(), 0, had
                    with open(part, "ab" if had else "wb") as f:
                        while block := r.read(BLOCK):
                            f.write(block)
                            done += len(block)
                            if time.monotonic() - shown > 1:
                                shown = time.monotonic()
                                progress(path.name, done, size, began, had)
            if part.stat().st_size >= size:
                print(f"\r  {path.name[:48]:48} checking{' ' * 40}", end="", flush=True)
                if checksum(part, listed):
                    part.replace(path)
                    print(f"\r  {path.name[:48]:48} done{' ' * 44}")
                    return path
                part.unlink()
                problem = "it arrived damaged"
            else:
                problem = "the connection was cut"
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise NeedsAccess(listed.get("page", listed["url"])) from e
            if e.code == 404:
                raise Stop(f"{path.name} isn't at its address any more: {listed['url']}") from e
            problem = f"the server said {e.code}"
        except (OSError, http.client.HTTPException) as e:
            if shutil.disk_usage(ROOT).free < BLOCK * 64:
                raise Stop("The disk is full. Make room and run the setup again. It carries on where it stopped.") from e
            problem = str(e)
        if n < TRIES:
            print(f"\n  {problem}, trying again")
            time.sleep(pause * n)
    raise Stop(f"{path.name} could not be downloaded: {problem}. Run the setup again later. It carries on where it stopped.")


def listed(*parts):
    return [f for f in json.loads((HERE / "files.json").read_text(encoding="utf-8")) if f["part"] in parts]


def get(files, yes=None):
    """Downloads the files. For the ones behind a licence page it asks for the user's own Hugging Face token, and forgets it afterwards."""
    token = os.environ.get("HF_TOKEN")
    for f in files:
        while True:
            try:
                download(f, token)
                break
            except NeedsAccess as e:
                if yes is not None or not sys.stdin.isatty():
                    raise Stop(f"{e} asks you to accept its licence first. Do that, then set HF_TOKEN to a read token and run the setup again.") from e
                print(f"""
  LTX-2.5 is free, but its makers want you to accept their licence first. This takes about two minutes, once:
    1. Open {e}, sign in or make a free account, and accept the terms on that page.
    2. Open https://huggingface.co/settings/tokens and make a token of the type "Read".
    3. Paste the token here and press Enter. It isn't shown, and it isn't saved.
""")
                token = getpass.getpass("  Token: ").strip()
                if not token:
                    raise Stop("Run the setup again when you have the token. Everything so far is kept.") from e


# ---------- the parts ----------

def do(*command, **options):
    if subprocess.run([str(c) for c in command], **options).returncode:
        raise Stop(f"This step failed: {Path(str(command[0])).name} {' '.join(str(c) for c in command[1:4])}. The lines above say why.")


def uv(*command):
    # Its Pythons and its cache stay in this folder too
    do(os.environ.get("UV", "uv"), *command, env=engine.clean_env(UV_PYTHON_INSTALL_DIR=str(TOOLS / "python"), UV_CACHE_DIR=str(TOOLS / "uv" / "cache"), UV_LINK_MODE="copy"))


def runs(python):
    """Whether this Python starts. It doesn't any more once the whole folder was moved."""
    return python.exists() and not subprocess.run([str(python), "-c", ""], capture_output=True, env=engine.clean_env(PYTHONNOUSERSITE="1")).returncode


def python_folder(folder, version, *packages):
    """An own small Python for one job. The mark stays until all of it is there, so a half finished one is made again."""
    python, unfinished = folder / "Scripts" / "python.exe", folder.with_name(folder.name + ".unfinished")
    if unfinished.exists() or not runs(python):
        folder.parent.mkdir(parents=True, exist_ok=True)
        unfinished.touch()
        for file in folder.glob("*.onnx"):  # downloaded into the folder, not part of its Python
            file.replace(folder.parent / file.name)
        uv("venv", "--clear", "--python", version, folder)
        for file in folder.parent.glob("*.onnx"):
            file.replace(folder / file.name)
        for wanted in packages:
            uv("pip", "install", "--python", python, *wanted)
        unfinished.unlink()
    return python


def unzip(archive, folder):
    """Unpacks a zip without its outermost folder. The result appears completely or not at all."""
    part = folder.with_name(folder.name + ".part")
    shutil.rmtree(part, ignore_errors=True)
    with zipfile.ZipFile(archive) as z:
        z.extractall(part)
    top = next(p for p in part.iterdir() if p.is_dir())
    shutil.move(top, folder)
    shutil.rmtree(part, ignore_errors=True)


def comfy(card):
    if not (COMFY / "python_embeded" / "python.exe").exists():
        maker, _, _, older = card
        archive = download(listed("comfy_" + maker + ("_cu126" if older else ""))[0])
        unpacker = download(listed("unpacker")[0])
        part = ROOT / "app.part"
        shutil.rmtree(part, ignore_errors=True)
        do(unpacker, "x", archive, f"-o{part}", "-y", "-bso0", "-bsp1")
        COMFY.parent.mkdir(exist_ok=True)
        shutil.move(next(part.glob("ComfyUI_windows_portable*")), COMFY)
        shutil.rmtree(part, ignore_errors=True)
        archive.unlink()
    where = COMFY / "ComfyUI" / "extra_model_paths.yaml"
    if not where.exists():
        where.write_text(f"videostudio:\n    base_path: {json.dumps((ROOT / 'models').as_posix() + '/', ensure_ascii=False)}\n    is_default: true\n"
                         + "".join(f"    {name}: {name}/\n" for name in FOLDERS), encoding="utf-8")


def ffmpeg():
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return
    archive = download(listed("ffmpeg")[0])
    unzip(archive, TOOLS / "ffmpeg")
    archive.unlink()


def senses():
    ears = python_folder(TOOLS / "ears", "3.12", ["-r", HERE / "ears.txt"])
    do(ears, "-c", "from faster_whisper import WhisperModel; WhisperModel('small.en', device='cpu', compute_type='int8')", env=engine.clean_env(PYTHONNOUSERSITE="1"))
    python_folder(TOOLS / "eyes", "3.11", ["-r", HERE / "eyes.txt"])
    get(listed("eyes"))


def voices(card):
    box = engine.BOX
    if not (box / "db" / "src").exists():
        archive = DOWNLOADS / "dramabox-code.zip"
        archive.parent.mkdir(exist_ok=True)
        with urllib.request.urlopen(request(BOX_CODE), timeout=60) as r, open(archive, "wb") as f:
            shutil.copyfileobj(r, f)
        box.mkdir(parents=True, exist_ok=True)
        unzip(archive, box / "db")
        archive.unlink()
    build = "cu126" if card[3] else "cu128"
    python_folder(box / "env", "3.11", ["torch==2.8.0", "torchaudio==2.8.0", "torchvision==0.23.0", "--index-url", f"https://download.pytorch.org/whl/{build}"],
                  ["-r", HERE / "voices.txt"])


def ollama_program():
    return shutil.which("ollama") or next((str(p) for p in [Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"] if p.exists()), None)


def language(memory, yes=None):
    program = ollama_program()
    if not program:
        if not ask("Ollama runs the script writer and the picture checker. Install it now?", True, yes):
            raise Stop("Install Ollama from https://ollama.com and run the setup again.")
        do("winget", "install", "--id", "Ollama.Ollama", "-e", "--source", "winget", "--accept-source-agreements", "--accept-package-agreements")
        program = ollama_program()
        if not program:
            raise Stop("Ollama was installed, but Windows doesn't know it yet. Run the setup again.")
    for _ in range(30):
        try:
            have = [m["name"] for m in brain.ollama("/tags", timeout=5)["models"]]
            break
        except engine.StudioError:
            subprocess.Popen([program, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=engine.NO_WINDOW)
            time.sleep(4)
    else:
        raise Stop("Ollama doesn't answer. Open it from the Start menu and run the setup again.")
    for name in dict.fromkeys([brain.MODEL, writer_for(memory)]):
        if name not in have:
            do(program, "pull", name)


# ---------- everything ----------

def check_links():
    """Asks every server whether the listed file is still there with the same size and checksum. Downloads nothing."""
    def look(f):
        try:
            with urllib.request.urlopen(request(f["url"], method="HEAD"), timeout=60) as r:
                size, tag = int(r.headers.get("X-Linked-Size") or r.headers["Content-Length"]), r.headers.get("X-Linked-ETag", "").strip('"')
                if size != f["size"]:
                    return f"size {size}, expected {f['size']}"
                return "another checksum" if len(tag) == 64 and tag != f.get("sha256") else None
        except urllib.error.HTTPError as e:
            return None if e.code in (401, 403) and "page" in f else f"answered {e.code}"  # behind its licence page
        except (OSError, TypeError) as e:
            return str(e)
    files = listed(*{f["part"] for f in json.loads((HERE / "files.json").read_text(encoding="utf-8"))})
    with ThreadPoolExecutor(8) as pool:
        bad = [(f["to"], problem) for f, problem in zip(files, pool.map(look, files)) if problem]
    for name, problem in bad:
        print(f"{name}: {problem}")
    print(f"{len(files) - len(bad)} of {len(files)} downloads are where they should be.")
    return 1 if bad else 0


def left_to_get(files):
    return sum(f["size"] - (p.stat().st_size if (p := ROOT / (f["to"] + ".part")).exists() else 0) for f in files if not (ROOT / f["to"]).exists())


def place(files):
    """The voice models go wherever DramaBox is."""
    if engine.BOX.is_relative_to(ROOT):
        return files
    return [f for f in files if not (engine.BOX / f["to"].removeprefix("tools/dramabox/")).exists()]


def main():
    a = argparse.ArgumentParser(description="Sets up Video Studio in its own folder.")
    a.add_argument("--yes", action="store_true", default=None, help="don't ask, take everything that needs no licence decision")
    a.add_argument("--programs-only", action="store_true", help="everything except the models")
    a.add_argument("--check-links", action="store_true", help="only see whether every download still exists")
    a = a.parse_args()
    if a.check_links:
        return check_links()
    if sys.platform != "win32":
        raise Stop("The setup is for Windows.")

    card = graphics_card()
    maker, name, memory, _ = card
    print(f"Video Studio goes into {ROOT}\nGraphics card: {name}{f', {memory:.0f} GB' if memory else ''}")
    if said := about_the_card(maker, memory):
        print(said)
    parts = ["base", "voices"]
    if not a.programs_only:
        # Its licence leaves these places out, so only the user can say yes
        print("\nMiniMax H3 films the best shots, but its licence doesn't cover the US, the EU, the UK and South Korea. LTX-2.5 films everywhere.")
        if ask("Are you outside those places, and do you want H3 too? (43 GB)", False, False if a.yes else None):
            parts.append("h3")
        if ask("Do you want to swap people in your own videos? (27 GB)", False, a.yes):
            parts.append("swap")
    models = [] if a.programs_only else place(listed(*parts))
    need, free = left_to_get(models) / 1e9 + (0 if (COMFY / "python_embeded").exists() else 35), shutil.disk_usage(ROOT).free / 1e9
    print(f"\nStill to download: about {need:.0f} GB, plus up to 25 GB for the script writer. Free on this disk: {free:.0f} GB.")
    print("You can close this window at any time. The next run carries on where this one stopped.")
    if need > free - 10 and not a.programs_only:
        raise Stop("That doesn't fit. Make room, or move the Video Studio folder to a bigger disk, and run the setup again.")
    if not ask("Start?", True, a.yes):
        return 1
    steps = [("ComfyUI, which runs the models", lambda: comfy(card)), ("ffmpeg, which cuts the films", ffmpeg), ("The speech and lip checks", senses),
             ("The voices", lambda: voices(card))]
    if not a.programs_only:
        steps += [("The models. This is the long part", lambda: get(models, a.yes)), ("The script writer", lambda: language(memory, a.yes))]
    for n, (what, step) in enumerate(steps, 1):
        print(f"\nStep {n} of {len(steps)}: {what}", flush=True)
        step()
    shutil.rmtree(TOOLS / "uv" / "cache", ignore_errors=True)
    if a.programs_only:
        return 0
    print("\nLast look:")
    return subprocess.run([str(COMFY / "python_embeded" / "python.exe"), "-s", "-X", "utf8", str(HERE / "check_setup.py")]).returncode


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Stop as e:
        print(f"\n{e}")
    except KeyboardInterrupt:
        print("\nStopped. The next run carries on from here.")
    sys.exit(1)
