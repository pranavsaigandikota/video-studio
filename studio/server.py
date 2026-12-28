"""Video Studio: a small local app over ComfyUI. Only reachable from this computer."""
import asyncio
import json
import logging
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from logging.handlers import RotatingFileHandler
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # ComfyUI's bundled Python does not add the script folder by itself

from aiohttp import web  # noqa: E402

import brain  # noqa: E402
import engine  # noqa: E402
import scene  # noqa: E402
import swap  # noqa: E402
import writer  # noqa: E402

log = logging.getLogger("studio")

PORT = 8191
ROOM = 5 << 30  # bytes that must be free on the disk before a job starts: one shot's raw frames take about 0.3 GB
JOBS = engine.OUTPUT / "studio"
UPLOADS = engine.ROOT / "uploads"
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}

jobs, lock, todo = {}, threading.RLock(), queue.Queue()
writing = asyncio.Lock()


# ---------- job store ----------

def save(job):
    folder = JOBS / job["id"]
    folder.mkdir(parents=True, exist_ok=True)
    engine.write_json(folder / "job.json", job, indent=1)


def update(job, **changes):
    with lock:
        job.update(changes)
        save(job)


def load():
    for f in JOBS.glob("*/job.json"):
        try:
            job = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if not isinstance(job, dict) or not {"id", "state", "kind", "settings", "created"} <= job.keys():
            continue  # some other file that happens to have this name
        if job["state"] in ("waiting", "working"):
            job.update(state="stopped", message="The app was closed. Press Continue to pick up where it left off.")
            save(job)
        for part in job.get("parts", []):  # a picture that was being remade when the app closed is gone
            part.update({key: None for key in ("still", "clip") if part.get(key) and not (JOBS / part[key].removeprefix("/media/").split("?")[0]).exists()})
        jobs[job["id"]] = job


def enqueue(job, action):
    with lock:
        if job["state"] in ("waiting", "working"):
            raise engine.StudioError("This one is already in the queue.")
        update(job, state="waiting", action=action, cancel=False, message="Waiting for its turn")
    todo.put(job["id"])


SHOWCASE = engine.ROOT / "Finished videos"


def keep(job, final, parts):
    """Puts the finished video and each of its clips where they are easy to find."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", job["title"]).strip(" .")[:60] or "Video"
    folder = SHOWCASE / f"{time.strftime('%Y-%m-%d', time.localtime(job['created']))} {name} ({job['id'][-4:]})"
    (folder / "clips").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(final, folder / f"{name}.mp4")
    for n, part in enumerate(parts, 1):
        if Path(part).exists():
            shutil.copyfile(part, folder / "clips" / f"Shot {n}.mp4")
    script = job["settings"].get("script")
    if script:
        (folder / "script.json").write_text(json.dumps(script, indent=1, ensure_ascii=False), encoding="utf-8")
    return folder


def build(job):
    kind = swap.SwapJob if job["kind"] == "swap" else scene.SceneJob
    return kind(job["id"], **{k: v for k, v in job["settings"].items() if k != "brief"})


def perform(job):
    """Does one job from the queue, from idea to finished video."""
    began, film = time.time(), None

    def parts():
        return film.parts() if film and job["kind"] == "scene" else job["parts"]
    try:
        if shutil.disk_usage(JOBS).free < ROOM:
            raise engine.StudioError(f"The disk is almost full. Free up at least {ROOM >> 30} GB, then press Continue.")
        update(job, state="working", message="Getting ready")
        brief = job["settings"].get("brief")
        if brief and "script" not in job["settings"]:  # an idea that still has to become a script
            update(job, message="Writing the script")
            script = writer.write(brief["idea"], brief["seconds"], int(job["created"]) % 100000, brief.get("people", ()))
            script["draft"] = bool(brief.get("draft"))
            job["settings"]["script"] = script
            update(job, title=(script.get("title") or job["title"])[:80])
        film = build(job)
        job["total"] = film.count
        stop = lambda: job["cancel"]  # noqa: E731
        if job["action"] == "preview":
            files = film.preview(stop)
            picks = [files[0], files[len(files) // 2], files[-1]]
            update(job, state="preview", previews=[engine.media(p) for p in picks],
                   message="Blue marks the person who will be replaced.")
            return

        def progress(done, total, note=None):
            update(job, done=done, total=total, parts=parts(), message=note or ("Joining the parts" if done == total else f"Rendering part {done + 1} of {total}"))

        final = film.run(progress, stop)
        if job["kind"] == "scene":
            job["folder"] = str(keep(job, final, [film.work / f"shot_{k:03d}.mp4" for k in range(film.count)]))
        update(job, state="done", result=engine.media(final), file=str(final), parts=parts(),
               message=f"Finished in {(time.time() - began) / 60:.0f} min")
        shutil.rmtree(film.staged, ignore_errors=True)  # copies ComfyUI worked from, about 20 MB a film. A redo makes them again
    except engine.StudioError as e:
        update(job, state="stopped" if job["cancel"] else "failed", message=str(e), parts=parts())
    except Exception as e:  # keep the queue alive whatever happens to one job
        log.exception("Job %s broke", job["id"])
        update(job, state="failed", message=f"{type(e).__name__}: {e}", parts=parts())
    finally:
        log.info("job %s %s after %.0f s: %s", job["id"], job["state"], time.time() - began, job["message"])


def wait_for_the_card(job, pause=2):
    """Only one thing uses the graphics card at a time, and nothing new starts while it has to cool down."""
    told = None
    while not job["cancel"]:
        why = "Waiting for the graphics card to cool down" if heat["paused"] else "Waiting for a script to be finished" if writing.locked() else None
        if not why:
            return
        if why != told:
            told = why
            update(job, message=why)
        time.sleep(pause)


def work():
    while True:
        job = jobs.get(todo.get())
        try:
            if job:
                wait_for_the_card(job)
            if job and job["cancel"]:
                update(job, state="stopped", message="Cancelled.")
            elif job:
                perform(job)
        except Exception:  # for instance a full disk, where even the job's state can't be saved. The queue goes on.
            log.exception("The queue had a problem")
            if job:
                job.update(state="failed", message="Something went wrong. Press Continue to try again.")


# ---------- looking after the graphics card ----------

HOT, COOL = 82, 62  # degrees C: pause at HOT (the card slows itself at 92), carry on once back at COOL
heat = {"now": None, "paused": None}


def small_card():
    """True when the graphics card has clearly less than 16 GB: the page then suggests drafts. Unknown cards count as big."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True,
                             timeout=10, creationflags=engine.NO_WINDOW).stdout
        return max(float(line) for line in out.split()) < 15000
    except (OSError, ValueError, subprocess.SubprocessError):
        return False


def temperature():
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"], capture_output=True, text=True,
                             timeout=10, creationflags=engine.NO_WINDOW).stdout
        return float(out.split()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


class HeatGuard:
    """Pauses the running job when the card stays hot, and continues it by itself after it has cooled."""
    def __init__(self):
        self.hot = 0

    def look(self, now):
        heat["now"] = now
        self.hot = self.hot + 1 if now is not None and now >= HOT else 0
        with lock:
            running = next((j for j in jobs.values() if j["state"] == "working"), None)
            paused = jobs.get(heat["paused"])
        if self.hot >= 3 and running and not heat["paused"]:
            heat["paused"] = running["id"]
            log.warning("Pausing %s at %.0f degrees", running["id"], now)
            update(running, cancel=True, message=f"Pausing: the graphics card reached {now:.0f}\u00b0C")
        elif paused and paused["state"] == "stopped":
            if now is not None and now <= COOL:
                heat["paused"] = None
                enqueue(paused, "render")
            else:
                at = f"{now:.0f}\u00b0C now" if now is not None else "its temperature can't be read right now"
                update(paused, message=f"Paused because the graphics card got hot ({at}). It carries on by itself below {COOL}\u00b0C.")
        elif heat["paused"] and (not paused or paused["state"] != "working"):  # continued by hand, finished, or deleted
            heat["paused"] = None


def watch_heat(read=temperature, wait=15):
    guard = HeatGuard()
    while True:
        try:
            guard.look(read())
        except Exception:  # the guard has to keep watching, whatever goes wrong once
            log.exception("The heat guard had a problem")
        time.sleep(wait)


# ---------- web ----------

@web.middleware
async def guard(request, handler):
    """Refuses other sites that try to reach the app through the browser."""
    origin = request.headers.get("Origin")
    if request.host not in ALLOWED_HOSTS or (origin and origin.split("://")[-1] not in ALLOWED_HOSTS):
        raise web.HTTPForbidden()
    try:
        return await handler(request)
    except engine.StudioError as e:
        return web.json_response({"error": str(e)}, status=400)
    except (KeyError, ValueError, TypeError) as e:
        return web.json_response({"error": f"Something in the form isn't right: {e}"}, status=400)


async def receive(request):
    """Reads a form, writing uploads to disk as they arrive because clips can be large."""
    if not request.content_type.startswith("multipart/"):
        raise engine.StudioError("Send this as a form.")
    folder = UPLOADS / uuid.uuid4().hex
    fields, files = {}, {}
    async for part in await request.multipart():
        if part.filename:
            suffix = re.sub(r"[^a-z0-9.]", "", Path(part.filename).suffix.lower())[:8]
            name = re.sub(r"[^a-z0-9_]", "", part.name.lower())
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"{name}{suffix}"
            with path.open("wb") as f:
                while chunk := await part.read_chunk(1 << 20):
                    f.write(chunk)
            if path.stat().st_size:
                files[name] = str(path)
        else:
            fields[part.name] = await part.text()
    return fields, files


def create(kind, title, settings):
    job = {"id": time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4], "kind": kind, "title": title[:80],
           "settings": settings, "created": time.time(), "state": "new", "action": "", "cancel": False,
           "done": 0, "total": 0, "message": "", "previews": [], "parts": [], "result": None, "file": None}
    if "brief" not in settings:
        job["total"] = build(job).count  # checks the settings before anything is queued
    with lock:
        jobs[job["id"]] = job
        save(job)
    return job


async def new_swap(request):
    fields, files = await receive(request)
    if "clip" not in files or "photo" not in files:
        raise engine.StudioError("Add both a clip and a photo.")
    if fields.get("consent") != "yes":
        raise engine.StudioError("Confirm that the photo is of you, or of someone who agreed to this.")
    settings = {"clip": files["clip"], "photo": files["photo"], "who": fields.get("who", ""),
                "prompt": fields.get("prompt", ""), "start": float(fields.get("start") or 0),
                "seconds": float(fields.get("seconds") or 5), "fps": int(fields.get("fps") or 24),
                "quality": fields.get("quality", "512p"), "fast": fields.get("speed", "fast") == "fast",
                "seed": int(fields.get("seed") or 42)}
    job = await asyncio.to_thread(create, "swap", fields.get("title") or f"Swap: {settings['who'] or 'person'}", settings)
    enqueue(job, "preview")
    return web.json_response(job)


async def write_script(request):
    """Idea in, script out. One at a time, and only while nothing renders: both need the graphics card."""
    body = await request.json()
    with lock:
        if any(j["state"] in ("waiting", "working") for j in jobs.values()):
            raise engine.StudioError("A video is being made right now. Write the next script when it's done, or stop it first.")
    if writing.locked():
        raise engine.StudioError("A script is already being written.")
    async with writing:
        script = await asyncio.to_thread(writer.write, str(body.get("idea", "")), int(body.get("seconds") or 30), int(time.time()) % 100000,
                                         [{"name": str(p.get("name", ""))[:40], "about": str(p.get("about", ""))[:600]} for p in body.get("people") or []])
    return web.json_response(script)


async def from_idea(request):
    """The hands-off way in: an idea, and optionally people with a photo and a voice recording. The script is written in the queue."""
    fields, files = await receive(request)
    idea, people = str(fields.get("idea", "")).strip(), []
    if len(idea) < 8:
        raise engine.StudioError("Describe your idea in a sentence or two.")
    for i, p in enumerate(json.loads(fields.get("people") or "[]")):
        if str(p.get("name", "")).strip():
            people.append({"name": str(p["name"]).strip()[:40], "about": str(p.get("about", "")).strip()[:600],
                           **({"photo": files[f"photo_{i}"]} if f"photo_{i}" in files else {}),
                           **({"voice_sample": files[f"sample_{i}"]} if f"sample_{i}" in files else {})})
    if any(p.get("photo") or p.get("voice_sample") for p in people) and fields.get("consent") != "yes":
        raise engine.StudioError("Confirm that any photos and recordings are of you, or of people who agreed to this.")
    brief = {"idea": idea, "seconds": int(fields.get("seconds") or 30), "people": people, "draft": fields.get("speed") == "draft"}
    job = await asyncio.to_thread(create, "scene", " ".join(idea.split()[:8]), {"brief": brief})
    enqueue(job, "render")
    return web.json_response(job)


async def new_scene(request):
    fields, files = await receive(request)
    script = json.loads(fields["script"])
    for i, person in enumerate(script.get("cast", [])):
        for key in ("photo", "voice_sample"):  # a script from somewhere else must not make the app open any file on this computer
            if person.get(key) and not Path(person[key]).resolve().is_relative_to(UPLOADS.resolve()):
                raise engine.StudioError(f"Upload the photo and recording of {person.get('name') or 'each person'} in the form. A path in the script isn't used.")
        if f"cast_{i}" in files:
            person["photo"] = files[f"cast_{i}"]
        if f"voice_{i}" in files:
            person["voice_sample"] = files[f"voice_{i}"]
    if any(p.get("photo") or p.get("voice_sample") for p in script.get("cast", [])) and fields.get("consent") != "yes":
        raise engine.StudioError("Confirm that any photos and recordings are of you, or of people who agreed to this.")
    job = await asyncio.to_thread(create, "scene", script.get("title") or "Untitled scene", {"script": script})
    enqueue(job, "render")
    return web.json_response(job)


def find(request):
    job = jobs.get(request.match_info["id"])
    if job is None:
        raise engine.StudioError("That job no longer exists.")
    return job


async def act(request):
    job, action = find(request), request.match_info["action"]
    if action == "render":
        enqueue(job, "render")
    elif action == "cancel":
        with lock:  # it may have finished just before the click
            if job["state"] in ("waiting", "working"):
                update(job, cancel=True, message="Stopping")
    elif action == "redo":
        if job["state"] in ("waiting", "working"):
            raise engine.StudioError("Stop this job before redoing part of it.")
        body = await request.json()
        k = int(body["part"])
        if not 0 <= k < job["total"]:
            raise engine.StudioError("There is no such part.")
        await asyncio.to_thread(build(job).redo, k)
        enqueue(job, "render")
    else:
        raise web.HTTPNotFound()
    return web.json_response(job)


def engine_up():
    try:
        engine.call("/system_stats", timeout=3)
        return True
    except engine.StudioError:
        return False


class Glance:
    """Remembers a slow answer for a moment. The page asks for the state every 2.5 seconds, in every open tab, and that shouldn't
    mean asking ComfyUI, Ollama and the disk each time, or making the page wait while one of them is busy."""
    def __init__(self, ask, keep):
        self.ask, self.keep, self.at, self.said, self.busy = ask, keep, None, None, asyncio.Lock()

    async def get(self):
        if self.at is None or time.monotonic() - self.at > self.keep:
            async with self.busy:
                if self.at is None or time.monotonic() - self.at > self.keep:
                    self.said, self.at = await asyncio.to_thread(self.ask), time.monotonic()
        return self.said


engine_state = Glance(engine_up, 4)
gaps = Glance(lambda: {"swap": swap.missing(), "scene": scene.missing(), "writer": brain.missing()}, 15)


SMALL_CARD = None  # asked once: it doesn't change while the app runs


async def state(_):
    up, missing = await asyncio.gather(engine_state.get(), gaps.get())
    with lock:  # the settings hold whole scripts and file paths, and the page doesn't use them
        listing = [{k: v for k, v in j.items() if k != "settings"} for j in sorted(jobs.values(), key=lambda j: -j["created"])]
    global SMALL_CARD
    if SMALL_CARD is None:
        SMALL_CARD = await asyncio.to_thread(small_card)
    return web.json_response({"comfy": up, "heat": heat["now"], "missing": missing, "jobs": listing, "small_card": SMALL_CARD}, headers={"Cache-Control": "no-store"})


async def serve_media(request):
    path = (JOBS / request.match_info["path"]).resolve()
    if not path.is_relative_to(JOBS.resolve()) or path.suffix not in (".png", ".mp4") or not path.is_file():
        raise web.HTTPNotFound()
    return web.FileResponse(path)


async def examples(_):
    """Every ready-made script, for the "Start from" menu."""
    found = {f.stem: json.loads(f.read_text(encoding="utf-8")) for f in sorted((HERE / "scripts").glob("*.json"))}
    return web.json_response(found)


async def index(_):
    return web.FileResponse(HERE / "index.html", headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff"})


def keep_log():
    """logs/studio.log: what the app did and how long it took, at most 3 files of 2 MB."""
    folder = engine.ROOT / "logs"
    folder.mkdir(exist_ok=True)
    file = RotatingFileHandler(folder / "studio.log", maxBytes=2 << 20, backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=[file, logging.StreamHandler()])
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)


def make_app():
    app = web.Application(middlewares=[guard], client_max_size=8 << 30)
    app.add_routes([
        web.get("/", index), web.get("/examples.json", examples), web.get("/api/state", state), web.get("/media/{path:.+}", serve_media),
        web.post("/api/swap", new_swap), web.post("/api/scene", new_scene), web.post("/api/make", from_idea), web.post("/api/write", write_script),
        web.post("/api/job/{id}/{action}", act),
    ])
    return app


def main():
    JOBS.mkdir(parents=True, exist_ok=True)
    keep_log()
    load()
    threading.Thread(target=work, daemon=True, name="queue").start()
    threading.Thread(target=watch_heat, daemon=True, name="heat").start()
    web.run_app(make_app(), host="127.0.0.1", port=PORT, print=lambda *_: print(f"Video Studio is at http://127.0.0.1:{PORT}"))


if __name__ == "__main__":
    main()
