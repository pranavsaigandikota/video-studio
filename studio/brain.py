"""The app's writer and checker: a local language model in Ollama that can also look at pictures."""
import base64
import json
import logging
import re
import time
import urllib.error
import urllib.request

from engine import StudioError, call

log = logging.getLogger("studio.brain")

OLLAMA = "http://127.0.0.1:11434/api"
MODEL = "qwen3-vl:8b-instruct"  # looks at pictures
RETRY = 5  # seconds before asking a failed Ollama again
WRITERS = ["qwen3.8:27b", "gemma4:12b", MODEL]  # writes scripts: the first one that is installed


def ollama(path, payload=None, timeout=300, tries=1):
    body = json.dumps(payload).encode() if payload is not None else None
    for n in range(1, tries + 1):
        req = urllib.request.Request(OLLAMA + path, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            problem = StudioError(f"The script writer reported a problem: {e.read().decode(errors='replace')[:300]}")
            if e.code < 500:
                raise problem from e
        except OSError:  # refused, reset or timed out
            problem = StudioError("The script writer isn't answering. Open Ollama from the Start menu, then try again.")
        if n < tries:  # it restarts its model runner by itself after a crash, which takes a few seconds
            log.warning("Ollama failed (%s), try %d of %d", problem, n, tries)
            time.sleep(RETRY * n)
    raise problem


def missing():
    try:
        return [] if any(m["name"] == MODEL for m in ollama("/tags", timeout=5)["models"]) else [MODEL]
    except StudioError:
        return [MODEL]


def writer():
    have = [m["name"] for m in ollama("/tags", timeout=5)["models"]]
    return next((w for w in WRITERS if w in have), MODEL)


def start():
    """The graphics card can't hold the video models and this one together, so ask ComfyUI to let go first."""
    call("/free", {"unload_models": True, "free_memory": True})


def stop():
    """Gives the memory back before the next render. Ollama would otherwise keep the model loaded."""
    for m in ollama("/ps", timeout=10).get("models", []):
        if m["name"] in WRITERS:
            ollama("/generate", {"model": m["name"], "keep_alive": 0})


def ask(prompt, shape, system="", pictures=(), temperature=0.7, seed=1, check=lambda d: d, tries=3, model=MODEL):
    """Asks for an answer in the given JSON shape. If `check` refuses it, asks again and says what was wrong."""
    said = {"role": "user", "content": prompt}
    if pictures:
        said["images"] = [base64.b64encode(p.read_bytes()).decode() for p in pictures]
    talk, problem = ([{"role": "system", "content": system}] if system else []) + [said], ""
    for n in range(tries):
        out = ollama("/chat", {"model": model, "messages": talk, "format": shape, "stream": False, "keep_alive": "2m",
                               **({"think": False} if model != MODEL else {}),
                               "options": {"temperature": temperature, "seed": seed + n, "num_ctx": 12288, "num_predict": 5000}}, timeout=1500, tries=3)
        text = out["message"]["content"]
        try:
            return check(json.loads(text))
        except (ValueError, KeyError, TypeError, StudioError) as e:
            problem = str(e)
            talk = talk[:2 if system else 1] + [{"role": "assistant", "content": text},
                                                {"role": "user", "content": f"That can't be used: {problem} Fix it and send the whole answer again."}]
    raise StudioError(f"The script writer couldn't get this right after {tries} tries: {re.sub(r'\s+', ' ', problem)[:200]}")
