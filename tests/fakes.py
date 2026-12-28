"""A stand-in for ComfyUI, so the whole app can be tested in seconds on a computer without a graphics card.

It speaks the same web API, "renders" small test pictures, and can be told to misbehave in the ways the real one has:
answering late, forgetting a render after a restart, or reporting an error.
"""
import json
import subprocess
import sys
import tempfile
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "studio"))

import checks  # noqa: E402
import engine  # noqa: E402
import scene  # noqa: E402
import swap  # noqa: E402

SMALL = "336x192"


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], check=True)


class FakeEngine:
    def __init__(self, folder):
        self.output = Path(folder) / "output"
        self.graphs, self.done, self.waiting, self.interrupted, self.freed = [], {}, [], [], 0
        self.broken_answers = 0  # how many times to hang up without an answer
        self.half_answers = 0  # how many answers to break off in the middle
        self.forgets = False  # knows nothing about its renders, like after a restart
        self.stuck = False  # never finishes
        self.error = None
        self.bad_seeds = set()  # clips filmed with these seeds cut to another view halfway
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def answer(self, data):
                raw = json.dumps(data).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                path = self.path.removeprefix("/api")
                if path.startswith("/history/"):
                    if outer.broken_answers > 0:
                        outer.broken_answers -= 1
                        self.connection.close()
                        return
                    if outer.half_answers > 0:
                        outer.half_answers -= 1
                        self.send_response(200)
                        self.send_header("Content-Length", "100")
                        self.end_headers()
                        self.wfile.write(b'{"half')
                        return
                    pid = path.split("/")[-1]
                    self.answer({pid: outer.done[pid]} if pid in outer.done and not outer.forgets else {})
                elif path == "/queue":
                    self.answer({"queue_running": [] if outer.forgets else [[0, p] for p in outer.waiting], "queue_pending": []})
                elif path.startswith("/object_info/"):
                    self.answer({path.split("/")[-1]: {}})
                else:
                    self.answer({})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                path = self.path.removeprefix("/api")
                if path == "/prompt":
                    self.answer({"prompt_id": outer.queue(body["prompt"])})
                    return
                if path == "/interrupt":
                    outer.interrupted.append(body.get("prompt_id"))
                    outer.waiting.clear()
                if path == "/free":
                    outer.freed += 1
                self.answer({})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/api"

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def queue(self, graph):
        pid = uuid.uuid4().hex
        self.graphs.append(graph)
        self.waiting.append(pid)
        if not (self.stuck or self.forgets):
            self.done[pid] = self.render(graph)
            self.waiting.remove(pid)
        return pid

    def render(self, graph):
        if self.error:
            return {"status": {"status_str": "error", "messages": [["execution_error", {"node_type": "KSampler", "exception_message": self.error}]]}}
        images, inputs = [], [n["inputs"] for n in graph.values()]
        frames = max([i["length"] for i in inputs if isinstance(i.get("length"), int)] + [1])
        seed = next((i["noise_seed"] for i in inputs if "noise_seed" in i), 0)
        for n in graph.values():
            prefix = Path(self.output, str(n["inputs"].get("filename_prefix", "")))
            if n["class_type"] == "SaveImage":
                prefix.parent.mkdir(parents=True, exist_ok=True)
                first = graph.get("v0", {}).get("inputs", {})
                size = "320x176" if first.get("width", 0) * 9 > first.get("height", 1) * 16 else SMALL  # a draft's frames are lower than 16:9
                half = f"testsrc=s={size}:r=24,trim=end_frame={frames}"
                if seed in self.bad_seeds:  # a sudden cut from one picture to a completely different one
                    half = (f"color=black:s={size}:r=24,trim=end_frame={frames // 3}[a];color=white:s={size}:r=24,trim=end_frame={frames - frames // 3}[b];"
                            "[a][b]concat=n=2:v=1")
                ffmpeg("-filter_complex", half, "-start_number", 1, f"{prefix}_%05d_.png")
                images += [{"filename": f.name, "subfolder": f.parent.relative_to(self.output).as_posix(), "type": "output"}
                           for f in sorted(prefix.parent.glob(prefix.name + "_*.png"))]
            if n["class_type"] == "SaveAudio":
                prefix.parent.mkdir(parents=True, exist_ok=True)
                ffmpeg("-f", "lavfi", "-i", "anoisesrc=a=0.002:r=48000:d=8", f"{prefix}_00001_.flac")
        return {"status": {"status_str": "success"}, "outputs": {"save": {"images": images}}}


class Studio:
    """Points every module at an empty folder and a fake engine, and puts everything back afterwards."""
    def __init__(self):
        self.box = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.box.name)
        self.engine, self.old = FakeEngine(self.root), []
        for name in ("input", "output"):
            (self.root / name).mkdir(exist_ok=True)
        for module in (engine, scene, swap, checks):
            for name, value in (("INPUT", self.root / "input"), ("OUTPUT", self.root / "output")):
                if hasattr(module, name):
                    self.set(module, name, value)
        self.set(engine, "COMFY", self.engine.url)
        self.set(engine, "POLL", 0.01)

    def set(self, module, name, value):
        self.old.append((module, name, getattr(module, name)))
        setattr(module, name, value)

    def close(self):
        for module, name, value in reversed(self.old):
            setattr(module, name, value)
        self.engine.close()
        self.box.cleanup()
