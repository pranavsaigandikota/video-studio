"""Films one shot of a finished job in several ways and measures time and quality, so speed settings are chosen by numbers.

    python bench.py 20261227-135017-73f4 4 base forecast easy

A two-step render comes first and isn't counted: loading the models takes over a minute, and only the first variant would pay
for it. The first variant is the reference for the others, and all are compared with the film's own clip. Results go to output/studio/bench/<job>-<shot>/results.json, with a clip
per variant next to it. The job itself is not changed. Stops by itself when the graphics card stays hot.
"""
import argparse
import asyncio
import json
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parent))  # ComfyUI's bundled Python does not add the script folder by itself

import checks  # noqa: E402
import engine  # noqa: E402
import scene  # noqa: E402

ENGINE = "http://127.0.0.1:8192"
HOT = 82  # degrees C, the same limit as the app's


def cached(kind, **options):
    """A variant that skips some of the model's steps by predicting them."""
    def change(g):
        g["cache"] = engine.node(kind, model=["unet", 0], **options)
        g["guider"]["inputs"]["model"] = ["cache", 0]
        return g
    return change


def steps(n):
    def change(g):
        g["sigmas"]["inputs"]["steps"] = n
        return g
    return change


VARIANTS = {
    "base": lambda g: g,
    "forecast": cached("ForecastCache", **scene.PREDICT),
    "forecast-mild": cached("ForecastCache", reuse_threshold=0.1, start_percent=0.15, end_percent=0.9, max_skip=1),
    "easy": cached("EasyCache", reuse_threshold=0.2, start_percent=0.15, end_percent=0.95, verbose=False),
    "steps12": steps(12),
}


def temperature():
    out = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu,power.draw,memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True).stdout
    return [float(x) for x in out.split(",")]


async def timed(graph):
    """Runs a graph and returns the seconds spent in every node, with the highest temperature and memory use seen."""
    me, spent, now, seen = uuid.uuid4().hex, {}, [None, 0.0], {"max_temp_c": 0, "max_vram_mb": 0, "watts": []}
    async with aiohttp.ClientSession() as web, web.ws_connect(f"{ENGINE.replace('http', 'ws')}/ws?clientId={me}", max_msg_size=0) as ws:
        async with web.post(f"{ENGINE}/prompt", json={"prompt": graph, "client_id": me}) as r:
            answer = await r.json()
            if "prompt_id" not in answer:
                raise engine.StudioError(f"ComfyUI rejected the graph: {json.dumps(answer)[:600]}")
        pid, began, hot, looked = answer["prompt_id"], time.monotonic(), 0, 0
        while True:
            try:
                m = await ws.receive(timeout=10)
            except asyncio.TimeoutError:
                m = None
            if time.monotonic() - looked > 10:
                looked = time.monotonic()
                t, watts, memory = await asyncio.to_thread(temperature)
                seen["max_temp_c"], seen["max_vram_mb"] = max(seen["max_temp_c"], t), max(seen["max_vram_mb"], memory)
                seen["watts"].append(watts)
                hot = hot + 1 if t >= HOT else 0
                if hot >= 3:
                    await web.post(f"{ENGINE}/interrupt", json={"prompt_id": pid})
                    raise engine.StudioError(f"Stopped: the graphics card stayed at {t:.0f} degrees.")
            if m is None:
                continue
            if m.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                raise engine.StudioError("The connection to ComfyUI was lost.")
            if m.type != aiohttp.WSMsgType.TEXT:
                continue
            said = m.json()
            data = said.get("data") or {}
            if data.get("prompt_id") != pid:
                continue
            if said["type"] == "execution_interrupted":
                raise engine.StudioError("The render was stopped.")
            if said["type"] == "execution_error":
                raise engine.StudioError(f"{data.get('node_type')}: {data.get('exception_message')}")
            if said["type"] == "executing":
                t = time.monotonic()
                if now[0]:
                    spent[now[0]] = spent.get(now[0], 0) + t - now[1]
                now = [data.get("node"), t]
                if data.get("node") is None:
                    break
        seen["watts"] = round(sum(seen["watts"]) / max(1, len(seen["watts"])))
        return round(time.monotonic() - began, 1), {k: round(v, 1) for k, v in sorted(spent.items(), key=lambda x: -x[1]) if v >= 0.1}, seen


def alike(clip, reference):
    """How close two clips are, frame by frame: SSIM, where 1 means identical."""
    log = subprocess.run(["ffmpeg", "-v", "info", "-i", str(clip), "-i", str(reference), "-lavfi", "[0:v][1:v]ssim", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    found = re.search(r"All:([\d.]+)", log)
    return float(found.group(1)) if found else None


def quality(clip, folder):
    """The same measurements the app's own checks use, without a language model."""
    folder.mkdir(exist_ok=True)
    out = subprocess.run([str(checks.EYES), str(engine.ROOT / "studio" / "eyes.py"), str(clip), str(folder)], capture_output=True, text=True, env=engine.clean_env()).stdout
    faces = [json.loads(line) for line in out.splitlines() if line.startswith("{")]
    return {"jumps": bool(checks.jumps(clip)), "lips": [round(f["speaking"] / max(f["resting"], 0.1), 2) for f in faces]}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("job")
    p.add_argument("shot", type=int, help="counted from 1")
    p.add_argument("variants", nargs="+", choices=VARIANTS)
    a = p.parse_args()
    k, script = a.shot - 1, json.loads((engine.OUTPUT / "studio" / a.job / "job.json").read_text(encoding="utf-8"))["settings"]["script"]
    job = scene.SceneJob(a.job, script)
    job._fit()
    shot, home = job.shots[k], engine.OUTPUT / "studio" / "bench" / f"{a.job}-{a.shot}"
    home.mkdir(parents=True, exist_ok=True)
    still = job._stage(job.work / f"still_{k:03d}.png", f"still_{k:03d}.png")
    talk = job._track(k, job.staged) if shot.get("lines") else None
    results = home / "results.json"
    found = json.loads(results.read_text()) if results.exists() else {}

    def film(name, change):
        prefix = f"studio/bench/{a.job}-{a.shot}/raw_{name}"
        shutil.rmtree(engine.OUTPUT / prefix, ignore_errors=True)
        graph = scene.h3_graph(still, job.film_prompt(k), shot["seconds"], job._seed(k, True), prefix, talk.relative_to(engine.INPUT).as_posix() if talk else None)
        return prefix, *asyncio.run(timed(change(graph)))

    shutil.rmtree(engine.OUTPUT / film("warm-up", steps(2))[0], ignore_errors=True)
    for name in a.variants:
        prefix, total, spent, seen = film(name, VARIANTS[name])
        clip = home / f"{name}.mp4"
        job.encode(engine.OUTPUT / prefix, talk, shot["seconds"], clip)
        shutil.rmtree(engine.OUTPUT / prefix, ignore_errors=True)
        found[name] = {"seconds": total, "sampling": spent.get("run"), "nodes": spent, **seen, **quality(clip, home / f"faces_{name}"),
                       "ssim_to_first": alike(clip, home / f"{a.variants[0]}.mp4") if name != a.variants[0] else 1.0,
                       "ssim_to_film": alike(clip, job.work / f"shot_{k:03d}.mp4")}
        results.write_text(json.dumps(found, indent=1))
        print(name, json.dumps(found[name]), flush=True)


if __name__ == "__main__":
    main()
