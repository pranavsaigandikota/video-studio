"""Person swap: replaces one person in a clip with the person in a reference photo (SCAIL-2).

The clip is cut into 81-frame segments. Each segment after the first is anchored on the last
5 frames of the one before it, so the person and colours carry over. Finished segments stay on
disk, so a job can resume, and one segment can be redone without starting again.
"""
import json
import math
import shutil
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUT = ROOT / "input"
OUTPUT = ROOT / "output"
COMFY = "http://127.0.0.1:8192/api"

SEGMENT = 81
OVERLAP = 5
STEP = SEGMENT - OVERLAP
AREAS = {"512p": 896 * 512, "704p": 1280 * 704}


NEEDS = [
    "diffusion_models/wan2.1_14B_SCAIL_2_int8_convrot.safetensors",
    "loras/wan2.1_SCAIL_2_DPO_lora_bf16.safetensors",
    "loras/lightx2v_I2V_14B_480p_cfg_step_distill_rank64_bf16.safetensors",
    "text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors",
    "clip_vision/clip_vision_h.safetensors",
    "vae/wan_2.1_vae.safetensors",
    "checkpoints/sam3.1_multiplex_fp16.safetensors",
]


def missing():
    return [n for n in NEEDS if not (ROOT / "models" / n).exists()]


class StudioError(RuntimeError):
    """A problem worth showing to the user as it is."""


def media(path):
    """Web address of a finished file. The stamp changes when the file does, so redone parts show up."""
    path = Path(path)
    return "/media/" + path.relative_to(OUTPUT / "studio").as_posix() + f"?v={int(path.stat().st_mtime)}"


# ---------- ffmpeg ----------

def run(args):
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise StudioError(f"{args[0]} failed: {r.stderr.strip()[-600:]}")
    return r.stdout


def probe(path):
    data = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]))
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if video is None:
        raise StudioError("That file has no video in it.")
    w, h = int(video["width"]), int(video["height"])
    rotation = next((abs(int(d["rotation"])) for d in video.get("side_data_list", []) if "rotation" in d), 0)
    if rotation in (90, 270):
        w, h = h, w
    return {
        "width": w,
        "height": h,
        "duration": float(video.get("duration") or data["format"]["duration"]),
        "audio": any(s["codec_type"] == "audio" for s in data["streams"]),
    }


def fit(width, height, quality):
    """Closest size to the source shape at the chosen quality, in the multiples of 32 the model needs."""
    scale = math.sqrt(AREAS[quality] / (width * height))
    return tuple(max(256, round(v * scale / 32) * 32) for v in (width, height))


def segment_count(frames):
    return 1 if frames <= SEGMENT else 1 + math.ceil((frames - SEGMENT) / STEP)


# ---------- ComfyUI ----------

def call(path, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(COMFY + path, data=body, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raise StudioError(f"ComfyUI rejected the job: {e.read().decode(errors='replace')[:1200]}") from e
    except urllib.error.URLError as e:
        raise StudioError("ComfyUI isn't running. Start Video Studio again.") from e


def render(graph, cancelled=lambda: False):
    """Queues a graph, waits for it, and returns the image files it saved."""
    pid = call("/prompt", {"prompt": graph, "client_id": uuid.uuid4().hex})["prompt_id"]
    while True:
        if cancelled():
            call("/queue", {"delete": [pid]})
            call("/interrupt", {"prompt_id": pid})
            raise StudioError("Cancelled.")
        done = call(f"/history/{pid}").get(pid)
        if done:
            break
        time.sleep(1.5)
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


def mask_nodes(chunk, photo, who):
    """Loads the clip segment and photo, and finds the person to replace in each."""
    return {
        "clip": node("LoadVideo", file=chunk),
        "frames": node("GetVideoComponents", video=["clip", 0]),
        "photo": node("LoadImage", image=photo),
        "sam": node("CheckpointLoaderSimple", ckpt_name="sam3.1_multiplex_fp16.safetensors"),
        "who": node("CLIPTextEncode", clip=["sam", 1], text=who),
        "human": node("CLIPTextEncode", clip=["sam", 1], text="human"),
        "track": node("SAM3_VideoTrack", images=["frames", 0], model=["sam", 0], conditioning=["who", 0],
                      detection_threshold=0.5, max_objects=1, detect_interval=1),
        "track_photo": node("SAM3_VideoTrack", images=["photo", 0], model=["sam", 0], conditioning=["human", 0],
                            detection_threshold=0.5, max_objects=1, detect_interval=1),
        "mask": node("SCAIL2ColoredMask", driving_track_data=["track", 0], ref_track_data=["track_photo", 0],
                     object_indices="", sort_by="area", replacement_mode=True),
    }


def preview_graph(chunk, photo, who, prefix):
    g = mask_nodes(chunk, photo, who)
    g["save"] = node("SaveImage", images=["mask", 0], filename_prefix=prefix)
    return g


def segment_graph(chunk, photo, who, prompt, size, seed, fast, prefix, tail=None):
    g = mask_nodes(chunk, photo, who)
    g.update({
        "unet": node("UNETLoader", unet_name="wan2.1_14B_SCAIL_2_int8_convrot.safetensors", weight_dtype="default"),
        "dpo": node("LoraLoaderModelOnly", model=["unet", 0], strength_model=1.0,
                    lora_name="wan2.1_SCAIL_2_DPO_lora_bf16.safetensors"),
        "clip_text": node("CLIPLoader", clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors", type="wan", device="default"),
        "vae": node("VAELoader", vae_name="wan_2.1_vae.safetensors"),
        "vision": node("CLIPVisionLoader", clip_name="clip_vision_h.safetensors"),
        "look": node("CLIPVisionEncode", clip_vision=["vision", 0], image=["photo", 0], crop="none"),
        "pos": node("CLIPTextEncode", clip=["clip_text", 0], text=prompt),
        "neg": node("CLIPTextEncode", clip=["clip_text", 0], text=""),
        "cond": node("WanSCAILToVideo", positive=["pos", 0], negative=["neg", 0], vae=["vae", 0],
                     width=size[0], height=size[1], length=SEGMENT, batch_size=1,
                     pose_strength=1.0, pose_start=0.0, pose_end=1.0,
                     video_frame_offset=0, previous_frame_count=OVERLAP, replacement_mode=True,
                     pose_video=["frames", 0], pose_video_mask=["mask", 0],
                     reference_image=["photo", 0], reference_image_mask=["mask", 1],
                     clip_vision_output=["look", 0]),
        "sampler": node("KSamplerSelect", sampler_name="euler"),
    })
    model = ["dpo", 0]
    if fast:
        g["distill"] = node("LoraLoaderModelOnly", model=model, strength_model=0.8,
                            lora_name="lightx2v_I2V_14B_480p_cfg_step_distill_rank64_bf16.safetensors")
        model = ["distill", 0]
    g["shift"] = node("ModelSamplingSD3", model=model, shift=5.0)
    g["sigmas"] = node("BasicScheduler", model=model, scheduler="simple", steps=6 if fast else 40, denoise=1.0)
    g["sample"] = node("SamplerCustom", model=["shift", 0], add_noise=True, noise_seed=seed, cfg=1.0 if fast else 5.0,
                       positive=["cond", 0], negative=["cond", 1], sampler=["sampler", 0], sigmas=["sigmas", 0],
                       latent_image=["cond", 2])
    g["decode"] = node("VAEDecode", samples=["sample", 1], vae=["vae", 0])
    result = ["decode", 0]
    if tail:
        g["tail_clip"] = node("LoadVideo", file=tail)
        g["tail"] = node("GetVideoComponents", video=["tail_clip", 0])
        g["cond"]["inputs"]["previous_frames"] = ["tail", 0]
        g["last"] = node("ImageFromBatch", image=["tail", 0], batch_index=OVERLAP - 1, length=1)
        g["fresh"] = node("ImageFromBatch", image=result, batch_index=OVERLAP, length=4096)
        g["match"] = node("ColorTransfer", image_target=["fresh", 0], image_ref=["last", 0],
                          method="reinhard_lab", source_stats="per_frame", strength=1.0)
        result = ["match", 0]
    g["save"] = node("SaveImage", images=result, filename_prefix=prefix)
    return g


# ---------- the job ----------

class SwapJob:
    def __init__(self, job_id, clip, photo, who, prompt="", start=0.0, seconds=5.0, fps=24,
                 quality="512p", fast=True, seed=42):
        if quality not in AREAS:
            raise StudioError(f"Unknown quality: {quality}")
        self.id, self.clip, self.photo = job_id, Path(clip), Path(photo)
        self.who = who.strip() or "person"
        self.prompt = prompt.strip() or f"A realistic, natural video of the {self.who}."
        self.start, self.fps, self.fast, self.seed = float(start), int(fps), fast, int(seed)
        self.info = probe(self.clip)
        left = self.info["duration"] - self.start
        if left <= 0:
            raise StudioError("The start time is after the end of the clip.")
        self.seconds = min(float(seconds), left)
        self.frames = max(1, int(self.seconds * self.fps))
        self.count = segment_count(self.frames)
        self.size = fit(self.info["width"], self.info["height"], quality)
        self.work = OUTPUT / "studio" / self.id
        self.staged = INPUT / "studio" / self.id

    def _name(self, path):
        return path.relative_to(INPUT).as_posix()

    def prepare(self):
        self.staged.mkdir(parents=True, exist_ok=True)
        self.work.mkdir(parents=True, exist_ok=True)
        photo = self.staged / "photo.png"
        if not photo.exists():
            run(["ffmpeg", "-y", "-v", "error", "-i", self.photo, "-frames:v", "1", "-vf",
                 "scale='min(1536,iw)':'min(1536,ih)':force_original_aspect_ratio=decrease", photo])
        full = self.staged / "driving.mp4"
        if not full.exists():
            # The last frame is held so the final segment is always a full 81 frames; the extra is cut at the end.
            total = SEGMENT + STEP * (self.count - 1)
            w, h = self.size
            part = full.with_name("driving.part.mp4")
            run(["ffmpeg", "-y", "-v", "error", "-ss", self.start, "-t", self.seconds, "-i", self.clip, "-an", "-vf",
                 f"fps={self.fps},scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h},"
                 f"tpad=stop=-1:stop_mode=clone", "-frames:v", total, "-c:v", "libx264", "-crf", "6",
                 "-pix_fmt", "yuv420p", part])
            part.replace(full)
        return photo, full

    def _chunk(self, full, k):
        out = self.staged / f"chunk_{k:03d}.mp4"
        if not out.exists():
            first = k * STEP
            part = out.with_name(f"chunk_{k:03d}.part.mp4")
            run(["ffmpeg", "-y", "-v", "error", "-i", full, "-vf",
                 f"trim=start_frame={first}:end_frame={first + SEGMENT},setpts=PTS-STARTPTS",
                 "-c:v", "libx264", "-crf", "6", "-pix_fmt", "yuv420p", part])
            part.replace(out)
        return out

    def _done(self, k):
        folder = self.work / f"seg_{k:03d}"
        files = sorted(folder.glob("*.png"))
        return files if len(files) == (SEGMENT if k == 0 else STEP) else None

    def _tail(self, k):
        """The last frames of segment k as a small clip the next segment is anchored on."""
        frames = self._done(k)[-OVERLAP:]
        folder = self.staged / f"tail_{k:03d}"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        for i, f in enumerate(frames):
            shutil.copyfile(f, folder / f"{i}.png")
        out = self.staged / f"tail_{k:03d}.mp4"
        run(["ffmpeg", "-y", "-v", "error", "-framerate", self.fps, "-i", folder / "%d.png",
             "-c:v", "libx264", "-crf", "1", "-pix_fmt", "yuv444p", out])
        return out

    def preview(self, cancelled=lambda: False):
        """Shows which person will be replaced, without the slow render."""
        photo, full = self.prepare()
        chunk = self._chunk(full, 0)
        files = render(preview_graph(self._name(chunk), self._name(photo), self.who,
                                     f"studio/{self.id}/mask/m"), cancelled)
        if not files:
            raise StudioError(f'Nobody matching "{self.who}" was found. Try describing their clothes or position.')
        return files

    def redo(self, k):
        """Forgets segment k and everything after it, because later segments build on it."""
        for i in range(k, self.count):
            shutil.rmtree(self.work / f"seg_{i:03d}", ignore_errors=True)

    def run(self, progress=lambda done, total: None, cancelled=lambda: False):
        if missing():
            raise StudioError("These model files aren't installed yet: " + ", ".join(Path(m).name for m in missing()))
        photo, full = self.prepare()
        for k in range(self.count):
            progress(k, self.count)
            if self._done(k):
                continue
            shutil.rmtree(self.work / f"seg_{k:03d}", ignore_errors=True)
            tail = self._name(self._tail(k - 1)) if k else None
            render(segment_graph(self._name(self._chunk(full, k)), self._name(photo), self.who, self.prompt,
                                 self.size, self.seed, self.fast, f"studio/{self.id}/seg_{k:03d}/f", tail), cancelled)
            if not self._done(k):
                raise StudioError(f"Segment {k + 1} came back with the wrong number of frames.")
        progress(self.count, self.count)
        return self.assemble()

    def assemble(self):
        ordered = [f for k in range(self.count) for f in self._done(k)][: self.frames]
        listing = self.work / "frames.txt"
        listing.write_text("".join(f"file '{f.as_posix()}'\nduration {1 / self.fps:.8f}\n" for f in ordered), encoding="utf-8")
        final = self.work / "final.mp4"
        args = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", listing]
        if self.info["audio"]:
            args += ["-ss", self.start, "-t", self.seconds, "-i", self.clip, "-map", "0:v", "-map", "1:a:0",
                     "-c:a", "aac", "-b:a", "256k"]
        args += ["-r", self.fps, "-frames:v", len(ordered), "-c:v", "libx264", "-crf", "14", "-preset", "slow",
                 "-pix_fmt", "yuv420p", "-metadata", "comment=AI-generated video", "-movflags", "+faststart", final]
        run(args)
        return final
