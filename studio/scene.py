"""Reference to video: portraits -> one opening still per shot -> a talking shot -> one finished scene.

Every shot's opening still is built from the same portraits (FLUX.2 Klein), which is what keeps faces
and clothes the same from shot to shot. The lines are recorded first (DramaBox), and the video model
(MiniMax H3, or LTX-2.5 where H3's licence doesn't apply) then films each still to its recording.
"""
import json
import logging
import math
import os
import re
import shutil
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

import brain
import checks
from engine import BOX, INPUT, MODELS, NO_WINDOW, OUTPUT, ROOT, Cancelled, StudioError, clean_env, media, missing_from, node, offers, render, run, seconds_of, write_json

log = logging.getLogger("studio.scene")

FPS = 24
HEAD = {"type": "object", "required": ["left", "top", "right", "bottom"], "properties": {k: {"type": "integer"} for k in ("left", "top", "right", "bottom")}}
RETAKES = 2  # how many new takes a shot may get when a check finds something wrong
WIDTH, HEIGHT = 1920, 1088
DRAFT = 1280, 704  # a draft: LTX-2.5's quick model alone, at its own size. About two minutes a shot on 16 GB.
LEAD = 0.6  # seconds of quiet acting before a line starts
LONGEST = 12  # seconds the longest shot can have
SOUNDS = ROOT / "studio" / "sounds"  # laughs, made once and reused
BAD = ("morphing, melting face, changing face, distorted features, wide open mouth, exaggerated expression, plastic skin, waxy skin, blurry, "
       "soft focus, warped hands, extra fingers, camera shake, flicker, cartoon, video game, subtitles, on-screen text")
NEEDS = [
    "diffusion_models/flux-2-klein-4b.safetensors",
    "text_encoders/qwen_3_4b_fp4_flux2.safetensors",
    "vae/flux2-vae.safetensors",
    "diffusion_models/ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors",
    "diffusion_models/ltx-2.5-22b-dev-transformer-int8-convrot.safetensors",
    "text_encoders/gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors",
    "latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors",
    "vae/ltx-2.5-video-vae-bf16.safetensors",
    "vae/ltx-2.5-audio-vae-bf16.safetensors",
    "checkpoints/sam3.1_multiplex_fp16.safetensors",  # counts hands
]


def missing():
    gone = missing_from(NEEDS)
    return gone if (BOX / "w" / "dramabox-dit-v1.safetensors").exists() else gone + ["DramaBox"]


# ---------- graphs ----------

def still_graph(prompt, refs, size, seed, prefix):
    """Makes one picture, optionally from reference pictures of the people in it."""
    g = {
        "unet": node("UNETLoader", unet_name="flux-2-klein-4b.safetensors", weight_dtype="default"),
        "clip": node("CLIPLoader", clip_name="qwen_3_4b_fp4_flux2.safetensors", type="flux2", device="default"),
        "vae": node("VAELoader", vae_name="flux2-vae.safetensors"),
        "pos": node("CLIPTextEncode", clip=["clip", 0], text=prompt),
        "neg": node("ConditioningZeroOut", conditioning=["pos", 0]),
        "noise": node("RandomNoise", noise_seed=seed),
        "sampler": node("KSamplerSelect", sampler_name="euler"),
        "sigmas": node("Flux2Scheduler", steps=4, width=size[0], height=size[1]),
        "empty": node("EmptyFlux2LatentImage", width=size[0], height=size[1], batch_size=1),
    }
    pos, neg = ["pos", 0], ["neg", 0]
    for i, ref in enumerate(refs):
        g[f"ref{i}"] = node("LoadImage", image=ref)
        g[f"fit{i}"] = node("ImageScaleToTotalPixels", image=[f"ref{i}", 0], upscale_method="lanczos",
                            megapixels=1.0, resolution_steps=16)
        g[f"enc{i}"] = node("VAEEncode", pixels=[f"fit{i}", 0], vae=["vae", 0])
        g[f"pos{i}"] = node("ReferenceLatent", conditioning=pos, latent=[f"enc{i}", 0])
        g[f"neg{i}"] = node("ReferenceLatent", conditioning=neg, latent=[f"enc{i}", 0])
        pos, neg = [f"pos{i}", 0], [f"neg{i}", 0]
    g["guide"] = node("CFGGuider", model=["unet", 0], positive=pos, negative=neg, cfg=1.0)
    g["sample"] = node("SamplerCustomAdvanced", noise=["noise", 0], guider=["guide", 0], sampler=["sampler", 0],
                       sigmas=["sigmas", 0], latent_image=["empty", 0])
    g["decode"] = node("VAEDecode", samples=["sample", 0], vae=["vae", 0])
    g["save"] = node("SaveImage", images=["decode", 0], filename_prefix=prefix)
    return g


def shot_graph(still, prompt, seconds, seed, prefix, line=None, size=(WIDTH, HEIGHT), fast=False, avoid=""):
    """Animates a still with speech and sound: a half-size pass with the full model, then a gentle 2x refine with the fast one.
    The full model decides the acting, and it keeps faces and mouths far steadier. `fast` skips it.
    `line` is a finished recording, exactly as long as the shot: it stays untouched and the lips follow it."""
    frames = seconds * FPS + 1
    g = {
        "unet": node("UNETLoader", weight_dtype="default",
                     unet_name="ltx-2.5-22b-distilled-transformer-comfy-int8-convrot.safetensors"),
        "clip": node("CLIPLoader", type="ltxv", device="default",
                     clip_name="gemma4-12b-with-proj-ltx-2.5-comfy-int8-convrot.safetensors"),
        "vae": node("VAELoader", vae_name="ltx-2.5-video-vae-bf16.safetensors"),
        "avae": node("VAELoader", vae_name="ltx-2.5-audio-vae-bf16.safetensors"),
        "up": node("LatentUpscaleModelLoader", model_name="ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors"),
        "img": node("LoadImage", image=still),
        "prep": node("LTXVPreprocess", image=["img", 0], img_compression=8),
        "pos": node("CLIPTextEncode", clip=["clip", 0], text=prompt),
        "neg": node("CLIPTextEncode", clip=["clip", 0],
                    text=BAD + avoid),
        "cond": node("LTXVConditioning", positive=["pos", 0], negative=["neg", 0], frame_rate=float(FPS)),
        "guide": node("LTXVDualCFGGuider", model=["unet", 0], positive=["cond", 0], negative=["cond", 1],
                      video_cfg=1.0, audio_cfg=1.0),
        "sampler": node("KSamplerSelect", sampler_name="euler_ancestral"),
        # first pass
        "v0": node("EmptyLTXVLatentVideo", width=size[0] // 2, height=size[1] // 2, length=frames, batch_size=1),
        "v1": node("LTXVImgToVideoInplace", vae=["vae", 0], image=["prep", 0], latent=["v0", 0], strength=1.0, bypass=False),
        "a0": node("LTXVEmptyLatentAudio", frames_number=frames, frame_rate=float(FPS), batch_size=1, audio_vae=["avae", 0]),
        "av0": node("LTXVConcatAVLatent", video_latent=["v1", 0], audio_latent=["a0", 0]),
        "n0": node("RandomNoise", noise_seed=seed),
        "s0": node("ManualSigmas", sigmas="1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0"),
        "r0": node("SamplerCustomAdvanced", noise=["n0", 0], guider=["guide", 0], sampler=["sampler", 0],
                   sigmas=["s0", 0], latent_image=["av0", 0]),
        "sep0": node("LTXVSeparateAVLatent", av_latent=["r0", 0]),
        # refine at full size
        "big": node("LTXVLatentUpsampler", samples=["sep0", 0], upscale_model=["up", 0], vae=["vae", 0]),
        "v2": node("LTXVImgToVideoInplace", vae=["vae", 0], image=["prep", 0], latent=["big", 0], strength=1.0, bypass=False),
        "av1": node("LTXVConcatAVLatent", video_latent=["v2", 0], audio_latent=["sep0", 1]),
        "n1": node("RandomNoise", noise_seed=seed + 1),
        "s1": node("ManualSigmas", sigmas="0.6800, 0.4600, 0.2200, 0.0"),
        "r1": node("SamplerCustomAdvanced", noise=["n1", 0], guider=["guide", 0], sampler=["sampler", 0],
                   sigmas=["s1", 0], latent_image=["av1", 0]),
        "sep1": node("LTXVSeparateAVLatent", av_latent=["r1", 0]),
        "frames": node("VAEDecodeTiled", samples=["sep1", 0], vae=["vae", 0], tile_size=512, overlap=64,
                       temporal_size=64, temporal_overlap=16),
        "sound": node("LTXVAudioVAEDecode", samples=["sep1", 1], audio_vae=["avae", 0]),
        "save": node("SaveImage", images=["frames", 0], filename_prefix=f"{prefix}/f"),
        "save_sound": node("SaveAudio", audio=["sound", 0], filename_prefix=f"{prefix}/sound"),
    }
    if not fast:
        g["full"] = node("UNETLoader", weight_dtype="default", unet_name="ltx-2.5-22b-dev-transformer-int8-convrot.safetensors")
        g["stg"] = node("LTXVSpatioTemporalGuidance", model=["full", 0], scale=1.0, blocks="29", start_percent=0.0, end_percent=1.0)
        # keeps the lips tied to the sound; without it small faces hardly move while they talk
        g["lips"] = node("LTXVModalityGuidance", model=["stg", 0], modality_scale=3.0, start_percent=0.0, end_percent=1.0)
        g["guide0"] = node("LTXVDualCFGGuider", model=["lips", 0], positive=["cond", 0], negative=["cond", 1], video_cfg=3.0, audio_cfg=3.0)
        g["plain"] = node("KSamplerSelect", sampler_name="euler")
        g["s0"] = node("LTXVScheduler", steps=30, max_shift=2.05, base_shift=0.95, stretch=True, terminal=0.1, latent=["v1", 0])
        g["r0"]["inputs"].update(guider=["guide0", 0], sampler=["plain", 0])
    if line:
        g["line"] = node("LoadAudio", audio=line)
        g["line_lat"] = node("LTXVAudioVAEEncode", audio=["line", 0], audio_vae=["avae", 0])
        g["keep"] = node("SolidMask", value=0.0, width=64, height=64)
        g["locked"] = node("SetLatentNoiseMask", samples=["line_lat", 0], mask=["keep", 0])
        for k in ("av0", "av1"):
            g[k]["inputs"]["audio_latent"] = ["locked", 0]
        for k in ("sound", "save_sound"):
            g.pop(k)
    return g


# MiniMax H3 films the shots when it is installed. In side-by-side tests it kept people facing each other where LTX turned
# them to the camera. Its licence does not cover the US, EU, UK or South Korea: delete its files there and LTX takes over.
H3 = ["diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors", "text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors",
      "vae/minimax_h3_video_vae_fp16.safetensors", "vae/minimax_h3_audio_vae_fp32.safetensors"]


# H3 leaves single white dots on dark clothes. Only a lone bright dot on a dark area is replaced, so faces stay as filmed.
SPECKS = ("format=yuv420p,split[sharp][copy];[copy]removegrain=m0=4:m1=0:m2=0[calm];"
          "[sharp][calm]lut2=c0='if(gt(x-y,8)*lt(y,70),y,x)':c1=x:c2=x")


def h3_ready(draft=False):
    """H3 films when it is installed, unless VIDEO_STUDIO_FILM_WITH=ltx asks for LTX-2.5, for example for a film that will be shown.
    A draft is always LTX-2.5."""
    return not draft and os.environ.get("VIDEO_STUDIO_FILM_WITH", "").lower() != "ltx" and all((MODELS / f).exists() for f in H3)


def filmed(seconds, draft=False):
    """Frames to film. H3 works in steps of 17 and was trained on five seconds and up, so short shots are filmed longer and cut."""
    if not h3_ready(draft):
        return seconds * FPS + 1
    want = max(124, seconds * FPS + 1)
    return want + (5 - want) % 17


# Some of H3's 20 steps can be predicted from the ones before them. Compared with bench.py: much faster, and the same shot to the
# eye. The numbers are in the readme. A script with "every_step": true is filmed without it, and so is everything on a ComfyUI that doesn't have the node.
PREDICT = {"reuse_threshold": 0.2, "start_percent": 0.15, "end_percent": 0.9, "max_skip": 2}


def h3_graph(still, prompt, seconds, seed, prefix, line=None, steps=20, predict=False):
    """The same job as shot_graph, done by H3 at its native size. The recording is pinned to the first frame."""
    unet, clip, vae, avae = (f.split("/")[1] for f in H3)
    g = {
        "unet": node("UNETLoader", unet_name=unet, weight_dtype="default"),
        "clip": node("CLIPLoader", clip_name=clip, type="minimax", device="default"),
        "vae": node("VAELoader", vae_name=vae), "avae": node("VAELoader", vae_name=avae),
        "img": node("LoadImage", image=still),
        "cond": node("MiniMaxH3ImageToVideo", clip=["clip", 0], vae=["vae", 0], width=1344, height=768, length=filmed(seconds),
                     first_frame=["img", 0], prompt="The scene starts from <Picture 1>. " + prompt),
        "noise": node("RandomNoise", noise_seed=seed), "sampler": node("KSamplerSelect", sampler_name="res_multistep"),
        "sigmas": node("BasicScheduler", model=["unet", 0], scheduler="simple", steps=steps, denoise=1.0),
        "guider": node("BasicGuider", model=["unet", 0], conditioning=["cond", 0]),
        "run": node("SamplerCustomAdvanced", noise=["noise", 0], guider=["guider", 0], sampler=["sampler", 0], sigmas=["sigmas", 0],
                    latent_image=["cond", 1]),
        "frames": node("VAEDecode", samples=["run", 0], vae=["vae", 0]),
        "save": node("SaveImage", images=["frames", 0], filename_prefix=f"{prefix}/f"),
    }
    if predict:
        g["cache"] = node("ForecastCache", model=["unet", 0], **PREDICT)
        g["guider"]["inputs"]["model"] = ["cache", 0]
    if line:
        g["line"] = node("LoadAudio", audio=line)
        g["pin"] = node("MiniMaxH3AddGuide", positive=["cond", 0], latent=["cond", 1], frame_idx=0, audio_vae=["avae", 0], audio=["line", 0])
        g["guider"]["inputs"]["conditioning"] = ["pin", 0]
    else:
        g["sound"] = node("VAEDecodeAudio", samples=["run", 0], vae=["avae", 0])
        g["save_sound"] = node("SaveAudio", audio=["sound", 0], filename_prefix=f"{prefix}/sound")
    return g


def sound_only(g):
    """Cuts a shot graph down to its quick first pass, for when only the sound is wanted."""
    g["sound"]["inputs"]["samples"] = ["sep0", 1]
    for k in ("up", "big", "v2", "av1", "n1", "s1", "r1", "sep1", "frames", "save"):
        g.pop(k)
    return g


def manner(line):
    """How a line is said. It always starts with a speaking verb: DramaBox reads "hesitates and speaks" out loud as a word.
    "says flatly" was spoken aloud too, in two lines of three, and "speaks flatly" never was. Movements don't belong here either."""
    first, *rest = [x.strip() for x in (line.get("how") or "").strip().rstrip(".,:").split(",")]
    rest = [x for x in rest if x and not re.match(r"(step|walk|turn|lean|look|glanc|mov|sit|stand|nod|shrug|point|reach|back)\w*ing\b", x, re.I)]
    how = re.sub(r"\bsays\b", "speaks", ", ".join([first, *rest]), flags=re.I) if first else "speaks quietly and naturally"
    if re.match(r"(speaks|says|whispers|murmurs|mutters|asks|answers|replies|jokes|teases)\b", how, re.I):
        return how
    return re.sub(r"^\w+s and (?=speaks|says)", "", how) if re.search(r"^\w+s and (speaks|says)", how) else f"speaks quietly, {how}"


def tighten(voice, longest=0.32):
    """Shortens long pauses inside a line, and the silence after it. A line of seven words once had two pauses of nearly a second:
    that sounds acted, and it stretched the shot to eight seconds, which is where the video model starts cutting to other views."""
    log = subprocess.run(["ffmpeg", "-v", "info", "-i", str(voice), "-af", f"silencedetect=n=-38dB:d={longest}", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    total = seconds_of(voice)
    starts, ends = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)], [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    cuts = []
    for a, b in zip(starts, ends + [total] * len(starts)):
        keep = 0.12 if b > total - 0.05 else longest  # little is needed after the last word
        if a > 0.05 and b - a > keep + 0.04:
            cuts.append((a + keep / 2, b - keep / 2))
    if not cuts:
        return
    away = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in cuts)
    part = Path(voice).with_suffix(".tight.wav")
    run(["ffmpeg", "-y", "-v", "error", "-i", voice, "-af", f"asetnsamples=n=64,aselect='not({away})',asetpts=N/SR/TB", part])
    part.replace(voice)


def trim(source, out, start, end, before=0.25, after=0.5):
    """Cuts a DramaBox take down to its words. The speech checker's times are rough, so the real edges are found by loudness:
    leftover silence at the front makes lips move before the voice. Pauses inside the line are held to about half a second."""
    run(["ffmpeg", "-y", "-v", "error", "-ss", max(0, start - before), "-to", end + after, "-i", source, "-af",
         "loudnorm=I=-18:TP=-2,aresample=48000,silenceremove=start_periods=1:start_threshold=-38dB:start_silence=0.08:"
         "stop_periods=-1:stop_duration=0.5:stop_threshold=-38dB:stop_silence=0.45,afade=t=in:d=0.03", "-ar", "48000", "-ac", "2", out])


# ---------- the job ----------

class SceneJob:
    def __init__(self, job_id, script):
        self.id, self.script, self.draft = job_id, script, bool(script.get("draft"))
        self.cast = {p["name"].strip(): p for p in script.get("cast", []) if p.get("name", "").strip()}
        self.shots, self.faces = script.get("shots", []), {}
        if not self.shots:
            raise StudioError("Add at least one shot.")
        for i, shot in enumerate(self.shots, 1):
            for name in list(shot.get("cast", [])) + [line["who"] for line in shot.get("lines", [])]:
                if name not in self.cast:
                    raise StudioError(f"Shot {i} mentions {name}, who isn't in the cast.")
            shot["seconds"] = max(2, min(10, int(shot.get("seconds") or 5)))
        self.count, self.unchecked = len(self.shots), set()
        self.look = script.get("look", "").strip()
        self.delivery = script.get("delivery", "").strip() or "in a low, calm murmur, barely changing expression"
        self.seed = int(script.get("seed") or 7)
        self.work = OUTPUT / "studio" / self.id
        self.staged = INPUT / "studio" / self.id

    @contextmanager
    def _timed(self, stage):
        """Adds the time a stage took to timings.json. A stage that is continued or repeated adds up, and a failed one counts too."""
        began = time.monotonic()
        try:
            yield
        finally:
            took = time.monotonic() - began
            log.info("%s: %s took %.1f s", self.id, stage, took)
            spent = self.timings()
            past = spent.get(stage, {"seconds": 0, "runs": 0})
            spent[stage] = {"seconds": round(past["seconds"] + took, 1), "runs": past["runs"] + 1}
            write_json(self.work / "timings.json", spent, indent=1)

    def timings(self):
        f = self.work / "timings.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

    def _takes(self):
        f = self.work / "takes.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

    def _marked(self, what, k):
        """Whether a check asked for something special in later takes of shot k: "calm" for still hands, "hush" for closed lips."""
        return k in self._takes().get(what, [])

    def _mark(self, what, k):
        takes = self._takes()
        takes[what] = sorted({*takes.get(what, []), k})
        write_json(self.work / "takes.json", takes)

    def _seed(self, k, clip=False):
        takes = self._takes()
        return self.seed + k * 101 + (takes.get(str(k), 0) + (takes.get(f"clip {k}", 0) if clip else 0)) * 7919

    def _next_take(self, key):
        takes = self._takes()
        takes[key] = takes.get(key, 0) + 1
        write_json(self.work / "takes.json", takes)

    def _stage(self, source, name):
        self.staged.mkdir(parents=True, exist_ok=True)
        out = self.staged / name
        shutil.copyfile(source, out)
        return out.relative_to(INPUT).as_posix()

    def _portrait(self, i, person, cancelled):
        out = self.work / f"cast_{i}.png"
        if not out.exists():
            if person.get("photo"):
                run(["ffmpeg", "-y", "-v", "error", "-i", person["photo"], "-frames:v", "1", "-vf",
                     "scale='min(1536,iw)':'min(1536,ih)':force_original_aspect_ratio=decrease", out])
            else:
                if person.get("prop"):
                    prompt = f"Photorealistic picture of {person['look']}. The whole object in view, plain grey backdrop, soft light."
                else:
                    prompt = (f"Photorealistic waist-up portrait of {person['look']}. Neutral grey backdrop, soft key light, "
                              "relaxed expression, facing the camera, natural skin texture with pores, 50mm lens.")
                files = render(still_graph(prompt, [], (1024, 1280), self.seed + i, f"studio/{self.id}/tmp_cast_{i}"), cancelled)
                shutil.move(files[-1], out)
        return self._stage(out, out.name)

    def _plate(self, k, cancelled):
        """One empty picture per location. Every shot there is built from it, so set and light stay the same."""
        place = " ".join(self.shots[k].get("place", "").split())
        if not place:
            return None
        places = list(dict.fromkeys(" ".join(s.get("place", "").split()) for s in self.shots))
        out = self.work / f"place_{places.index(place)}.png"
        if not out.exists():
            prompt = (f"Cinematic film still of an empty location, photorealistic, nobody in it. {place} {self.look} "
                      "Seen straight on at eye level, 35mm lens.")
            files = render(still_graph(prompt, [], (WIDTH, HEIGHT), self.seed + 5000 + places.index(place),
                                       f"studio/{self.id}/tmp_{out.stem}"), cancelled)
            shutil.move(files[-1], out)
        return self._stage(out, out.name)

    def _master(self, k):
        """The scene's opening shot, which every later shot in the same room continues from. None for the opening shot itself."""
        room, side = self.shots[k].get("set"), self.shots[k].get("close")
        if side:  # a close-up comes from the last picture that showed this person's face and the wall behind them
            who = self._people(k)[0]
            for i in range(k - 1, -1, -1):
                s = self.shots[i]
                if s.get("set") == room and not s.get("close") and s.get("place") == self.shots[k].get("place") and who in s.get("cast", []) and who not in s.get("behind", []):
                    return i
        first = next((i for i, s in enumerate(self.shots) if room and s.get("set") == room), k)
        return first if first < k and set(self._people(k)) & set(self._people(first)) else None

    def _wears(self, name):
        """The clothes in words too: a portrait often doesn't show where the sleeves end, or the trousers at all."""
        said = re.search(r"\bwearing\b(?: clean, neat clothes:)?\s*(.+)", self.cast[name].get("look", ""), re.S)
        return f", wearing {said.group(1).strip().rstrip('.')}" if said else ""

    def _still(self, k, portraits, cancelled):
        out = self.work / f"still_{k:03d}.png"
        if not out.exists():
            shot = self.shots[k]
            # Someone filmed from behind is described in words only: with a portrait to copy, they turned up twice.
            behind = [n for n in shot.get("behind", []) if n in self.cast]
            people = [n for n in shot.get("cast", []) if n not in behind]
            who = " ".join(f"The object in image {n + 1} is the {name.lower()}: keep exactly the same design."
                           if self.cast[name].get("prop") else
                           f"The person from image {n + 1} is {name}: keep the same face, hair and clothes{self._wears(name)}."
                           for n, name in enumerate(people))
            order = [n for n in self._people(k) if n not in behind]
            if len(order) == 1:
                who += f" {order[0]} is the only person whose face is visible and appears once. The room behind is empty."
            elif order:
                who += f" Exactly {len(order)} people are in the picture, each once, from left to right: {', then '.join(order)}."
            for name in behind:
                side = "left" if self._people(k)[0] == name else "right"
                who += (f" At the {side} edge, close to the camera, is only the back of the head and one shoulder of "
                        f"{self.cast[name]['look']}. That face is turned away and not visible.")
            if order and not self._to_camera(k):
                who += (" Candid moment from a scene: nobody looks into the camera and nobody poses. The reference pictures only show "
                        "what people look like, so turn heads and bodies as the action describes, including from behind.")
            refs, plate = [portraits[n] for n in people], self._plate(k, cancelled)
            if plate:
                refs.append(plate)
                who += (f" The location is image {len(refs)}: keep the same set, walls, light source, light direction, "
                        "colour and brightness, with the people lit by that same light. Don't copy its framing: "
                        "the camera now shows a different view, as described, and in a close-up the face fills the picture.")
            first, action = self._master(k), shot.get("action", "")
            if shot.get("close") and first is not None:
                return self._close_up(k, first, portraits, cancelled)
            if first is not None:
                refs.append(self._still(first, portraits, cancelled))
                who += (f" Image {len(refs)} is the same scene a moment earlier, from another camera position. Continue it: the same people in the same seats or "
                        "standing places, the same table and furniture between and around them, the same objects, clothes, hair and light. "
                        "Only the camera has moved, so don't copy its framing.")
            if self._marked("calm", k) and shot.get("gesture"):
                # Asking for the same gesture again gave the same extra hands. The camera model can make the gesture itself, from a plain pose.
                action = action.replace(shot["gesture"], "Everyone keeps still, with exactly two arms and two hands each"
                                        + (f", held as in image {len(refs)}." if first is not None else ", relaxed and low."))
            prompt = (f"Cinematic film still, photorealistic. {shot.get('place', '')} {action} "
                      f"{shot.get('camera', '')} {who} {self.look}")
            files = render(still_graph(prompt, refs, (WIDTH, HEIGHT), self._seed(k),
                                       f"studio/{self.id}/tmp_still_{k:03d}"), cancelled)
            shutil.move(files[-1], out)
        return self._stage(out, out.name)

    def _close_up(self, k, first, portraits, cancelled):
        """Cuts the face out of an earlier picture and redraws it sharply, so person, wall and light stay the same. Asked for a new
        picture instead, the model stayed far away and made the shoulder at the edge into a second copy of the person."""
        from PIL import Image
        self._still(first, portraits, cancelled)
        shot, who, out, near = self.shots[k], self._people(k)[0], self.work / f"still_{k:03d}.png", self.work / f"near_{k:03d}.png"
        img = Image.open(self.work / f"still_{first:03d}.png").convert("RGB")
        brain.start()
        try:
            b = brain.ask(f"Find the head (hair to chin) of the person on the {shot['close']} whose face is visible. Give its box, each number from 0 to 1000 "
                          "as a share of the picture's width or height.", HEAD, pictures=[self.work / f"still_{first:03d}.png"], temperature=0)
        finally:
            brain.stop()
        tall, middle = (b["bottom"] - b["top"]) / 1000, (b["left"] + b["right"]) / 2000
        if not 0.08 < tall < 0.7 or (middle < 0.5) != (shot["close"] == "left"):  # not a believable head: take the usual spot
            tall, middle, b = 0.25, 0.26 if shot["close"] == "left" else 0.74, {"top": 180}
        size = min(0.52, max(0.36, 2 * tall))
        x, y = min(max(0, middle - size / 2), 1 - size), min(max(0, b["top"] / 1000 - 0.22 * tall), 1 - size)
        img.crop((int(x * img.width), int(y * img.height), int((x + size) * img.width), int((y + size) * img.height))).resize((WIDTH, HEIGHT), Image.LANCZOS).save(near)
        way = "right" if shot["close"] == "left" else "left"
        prompt = ("Redraw image 1 as a sharp, finely detailed close-up film still with exactly the same framing: the same person, pose, clothes, light and the same wall and "
                  f"things behind. {who} is alone in the picture and looks to the {way}, past the camera. Image 2 shows the same person's face up close, only for its details: "
                  f"don't add anybody. {self.look}")
        files = render(still_graph(prompt, [self._stage(near, near.name), portraits[who]], (WIDTH, HEIGHT), self._seed(k), f"studio/{self.id}/tmp_still_{k:03d}"), cancelled)
        shutil.move(files[-1], out)
        return self._stage(out, out.name)

    def _people(self, k):
        return [n for n in self.shots[k].get("cast", []) if not self.cast[n].get("prop")]

    def _to_camera(self, k):
        """People only look into the lens when the shot asks for it."""
        said = f"{self.shots[k].get('action', '')} {self.shots[k].get('camera', '')}".lower()
        return any(w in said for w in ("into the camera", "at the camera", "to the camera", "facing the camera"))

    def _moving(self, k):
        """The camera stays still unless the shot asks for a move. Drifting cameras are where faces melted."""
        return any(w in self.shots[k].get("camera", "").lower() for w in ("dolly", "pan ", "pans", "push in", "pushes in", "tracking", "crane", "zoom"))

    def _describe(self, k, name):
        """How the video model can recognise someone. It sees the still but has never heard their name."""
        order, p = self._people(k), self.cast[name]
        spot = ""
        if len(order) > 1 and name in order:
            i = order.index(name)
            spot = "on the left" if i == 0 else "on the right" if i == len(order) - 1 else "in the middle"
        text = p.get("short") or ("the person" if spot else p["look"])
        return f"{text} {spot}".strip()

    def _prompt(self, k):
        shot, bits, order = self.shots[k], [], self._people(k)
        action = shot.get("action", "")
        for name in order:
            said = self._describe(k, name)
            low, high = said[0].lower() + said[1:], said[0].upper() + said[1:]
            action = re.sub(rf"(^|[.!?]\s+){re.escape(name)}\b", lambda m: m.group(1) + high, action)
            action = re.sub(rf"\b{re.escape(name)}\b", lambda m: low, action)
        # The opening picture already shows the people, the room and the light. Describing them again makes the model redraw them.
        bits += ["Static locked-off camera on a tripod." if not self._moving(k) else shot.get("camera", ""), action]
        lines = shot.get("lines", [])
        for i, line in enumerate(lines):
            p, said = self.cast[line["who"]], self._describe(k, line["who"])
            if line.get("offscreen"):
                bits.append(f"Voice-over from an unseen narrator, in {p.get('voice') or 'a natural voice'}, close and quiet: "
                            f"\"{line['text']}\" Nobody in the picture speaks.")
                continue
            start = "" if len(lines) == 1 else "First, " if i == 0 else "Then, "
            said = start + (said[0].lower() if start else said[0].upper()) + said[1:]
            # Never describe the mouth here: measured on the same line, doing so made it open wider.
            bits.append(f"{said} {manner(line)}: \"{line['text']}\"")
            quiet = [self._describe(k, n) for n in order if n != line["who"]]
            if quiet:
                bits.append(f"During this line {' and '.join(q[0].lower() + q[1:] for q in quiet)} only listens, mouth closed and still.")
        if not lines:
            bits.append("Nobody speaks. Everyone stays silent from beginning to end, with the mouth closed and still.")
        if order and not self._to_camera(k):
            bits.append("Nobody ever looks into the camera.")
        if not lines:
            bits += [f"Sound: {shot['sound']}" if shot.get("sound") else "", "No music."]
        return " ".join(b.strip() for b in bits if b.strip())

    # ---------- sound ----------

    def _spoken(self):
        """What DramaBox made: {"0-1": {"file": ..., "seconds": ...}} for shot 0, line 1."""
        f = self.work / "voices.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

    def _speak(self, cancelled, say):
        """Records every line before any filming. A line with wrong words is spoken again, which takes seconds."""
        done = self._spoken()
        todo = {f"{k}-{i}": line for k, s in enumerate(self.shots) for i, line in enumerate(s.get("lines", [])) if f"{k}-{i}" not in done}
        if not todo:
            return
        people = {}
        for name in dict.fromkeys(line["who"] for line in todo.values()):
            p = self.cast[name]
            she = bool(re.search(r"\b(woman|girl|lady|she|her)\b", f"{p.get('look', '')} {p.get('short', '')}", re.I))
            people[name] = {"noun": "woman" if she else "man", "sample": None, "file": str(self.work / f"voice_{list(self.cast).index(name)}.wav"), "seed": self.seed + 40 + list(self.cast).index(name),
                            "audition": (f"A {'woman' if she else 'man'} speaks in {p.get('voice') or 'a natural voice'}, \"So, I had a look at it this morning, and honestly, "
                                         f"it's fine.\" {'She' if she else 'He'} chuckles softly, \"I made some tea, sat down, and nobody bothered me for a whole hour.\"")}
            if p.get("voice_sample"):
                sample = self.work / f"sample_{list(self.cast).index(name)}.wav"
                run(["ffmpeg", "-y", "-v", "error", "-i", p["voice_sample"], "-vn", "-t", "10", "-af", "loudnorm=I=-20:TP=-2", "-ar", "48000", "-ac", "2", sample])
                people[name]["sample"] = str(sample)
        folder, best = self.work / "voices", {}
        folder.mkdir(parents=True, exist_ok=True)
        env = clean_env(PYTHONNOUSERSITE="1", PYTHONUTF8="1", HF_HUB_OFFLINE="1", DRAMABOX=str(BOX))
        brain.start()  # frees the graphics card
        for take in range(RETAKES + 1):
            if cancelled():
                raise Cancelled
            say(f"Recording {len(todo)} lines")
            lines = [{"id": f"{key}_take{take}", "who": line["who"], "seed": self._seed(int(key.split("-")[0])) + take * 17, "prompt":
                      f"A {people[line['who']]['noun']} {manner(line if take < RETAKES else {})}, \"{line['text']}\""} for key, line in todo.items()]
            (folder / "lines.json").write_text(json.dumps({"out": str(folder), "people": people, "lines": lines}), encoding="utf-8")
            made = subprocess.run([str(BOX / "env" / "Scripts" / "python.exe"), str(ROOT / "studio" / "actors.py"), str(folder / "lines.json")], cwd=BOX / "db",
                                  env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
            files = {key: folder / f"{key}_take{take}.wav" for key in todo}
            if made.returncode or not all(f.exists() for f in files.values()):
                raise StudioError("DramaBox stopped: " + ((made.stderr or made.stdout).strip().splitlines() or ["no message"])[-1][:300])
            heard = checks.listen(files.values())
            for key, f in files.items():
                h = heard.get(str(f)) or {"text": todo[key]["text"], "start": 0, "end": 60}
                match = checks.words_match(todo[key]["text"], h["text"]) if h["text"] else 0
                part = checks.only(todo[key]["text"], h.get("words", [])) if match < 0.95 else None
                if part:  # the line itself is right and a pause sets it apart from the stray words: keep it and cut them off
                    match = 1.0
                    h = {"text": h["text"], "start": part[0], "end": part[1], "room": (min(0.25, part[2] / 2), min(0.5, part[3] / 2))}
                if h["text"] and match > best.get(key, (0,))[0]:
                    best[key] = (match, f, h)
            todo = {key: line for key, line in todo.items() if best.get(key, (0,))[0] < 0.95}  # one extra word is already too much
            if not todo:
                break
        for key, (match, f, h) in best.items():
            out = folder / f"{key}.wav"
            trim(f, out, h["start"], h["end"], *h.get("room", ()))
            tighten(out)
            done[key] = {"file": out.name, "seconds": round(seconds_of(out), 2), "match": round(match, 2)}
        if todo and any(key not in done for key in todo):
            raise StudioError("DramaBox couldn't say one of the lines. Try different words.")
        write_json(self.work / "voices.json", done)

    def _laugh_kind(self, k):
        said = self.shots[k].get("sound", "").lower()
        return "big" if re.search(r"burst|applau|cheer|laughs", said) else "chuckle" if "chuckl" in said else None

    def _fit(self):
        """Gives every shot the length its own lines need."""
        spoken = self._spoken()
        for k, shot in enumerate(self.shots):
            mine = [spoken[f"{k}-{i}"]["seconds"] for i in range(len(shot.get("lines", []))) if f"{k}-{i}" in spoken]
            if mine:
                if LEAD + sum(mine) + 0.35 * (len(mine) - 1) > LONGEST:
                    raise StudioError(f"The lines in shot {k + 1} take {sum(mine):.0f} seconds to say, and one shot can be {LONGEST} at most. Split them over two shots.")
                tail = {"big": 1.5, "chuckle": 0.9, None: 0.5}[self._laugh_kind(k)]
                shot["seconds"] = max(3, min(LONGEST, math.ceil(LEAD + sum(mine) + 0.35 * (len(mine) - 1) + tail - 0.2)))

    def _track(self, k, folder):
        """One sound file, exactly as long as the shot, with its lines in place."""
        shot, spoken = self.shots[k], self._spoken()
        files = [self.work / "voices" / spoken[f"{k}-{i}"]["file"] for i in range(len(shot.get("lines", [])))]
        out, graph, at = folder / f"line_{k:03d}.wav", [], LEAD
        for i in range(len(files)):
            graph.append(f"[{i}:a]adelay={round(at * 1000)}:all=1[d{i}]")
            at += spoken[f"{k}-{i}"]["seconds"] + 0.35
        graph.append("".join(f"[d{i}]" for i in range(len(files))) + f"amix=inputs={len(files)}:normalize=0,apad[out]")
        run(["ffmpeg", "-y", "-v", "error", *[x for f in files for x in ("-i", f)], "-filter_complex", ";".join(graph), "-map", "[out]",
             "-t", filmed(shot["seconds"], self.draft) / FPS, "-ar", "48000", "-ac", "2", out])
        return out

    def _noise(self, out, prompt, seconds, seed, cancelled):
        """Makes a sound without speech, such as laughter or the hum of a room."""
        if not out.exists():
            name = f"studio/{self.id}/raw_{out.stem}"
            shutil.rmtree(OUTPUT / name, ignore_errors=True)
            still = self._stage(next(iter(sorted(self.work.glob("place_*.png")) or sorted(self.work.glob("still_*.png")))), "sound.png")
            render(sound_only(shot_graph(still, prompt, seconds, seed, name, size=(768, 448), fast=True)), cancelled)
            out.parent.mkdir(parents=True, exist_ok=True)
            run(["ffmpeg", "-y", "-v", "error", "-i", sorted((OUTPUT / name).glob("sound*"))[0], "-ar", "48000", "-ac", "2", out])
            shutil.rmtree(OUTPUT / name, ignore_errors=True)
        return out

    def _sounds(self, cancelled):
        """The audience, shared by all videos, and one background sound per room."""
        for kind, words in (("chuckle", "a live studio audience chuckles softly for two seconds, then goes quiet"),
                            ("big", "a live studio audience of two hundred people bursts into warm laughter, which slowly fades away")):
            if any(self._laugh_kind(k) == kind and s.get("lines") for k, s in enumerate(self.shots)):
                for n in (1, 2, 3):
                    self._noise(SOUNDS / f"{kind}_{n}.wav", f"An empty stage set. Nobody is in the picture and nobody speaks. Sound: {words}. No music. No words.", 4, 600 + n, cancelled)
        for n, room in enumerate(dict.fromkeys(self._room(k) for k in range(self.count))):
            hush = next((s["sound"] for k, s in enumerate(self.shots) if self._room(k) == room and s.get("sound") and not self._laugh_kind(k)), "quiet room tone")
            self._noise(self.work / f"room_{n}.wav", f"An empty room, nothing moves. Nobody speaks. Sound: {hush}, very quiet and steady. No music. No words.", 6, self.seed + 700 + n, cancelled)

    def _room(self, k):
        return " ".join((self.shots[k].get("set") or self.shots[k].get("place", "")).split()).lower()

    def _clip(self, k, still, cancelled):
        out = self.work / f"shot_{k:03d}.mp4"
        if out.exists():
            return out
        folder = self.work / f"raw_{k:03d}"
        shutil.rmtree(folder, ignore_errors=True)
        seconds = self.shots[k]["seconds"]
        lines = self.shots[k].get("lines", [])
        talk = self._track(k, self.staged) if lines else None
        if lines and all(line.get("offscreen") for line in lines):  # a narrator: nobody's lips may follow the voice
            run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", filmed(seconds, self.draft) / FPS, self.staged / "silence.wav"])
        follow = self.staged / "silence.wav" if lines and all(line.get("offscreen") for line in lines) else talk
        if not lines and self._marked("hush", k):  # somebody spoke here in the last take: a silent recording to follow keeps the lips shut
            run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", filmed(seconds, self.draft) / FPS, self.staged / "silence.wav"])
            follow = talk = self.staged / "silence.wav"
        shot = (still, self.film_prompt(k), seconds, self._seed(k, True), f"studio/{self.id}/raw_{k:03d}", follow.relative_to(INPUT).as_posix() if follow else None)
        if h3_ready(self.draft):
            render(h3_graph(*shot, predict=not self.script.get("every_step") and offers("ForecastCache")), cancelled)
        else:
            render(shot_graph(*shot, avoid=self._strangers(k), **({"size": DRAFT, "fast": True} if self.draft else {})), cancelled)
        part = out.with_name(f"shot_{k:03d}.part.mp4")
        self.encode(folder, talk, seconds, part, h3_ready(self.draft))
        part.replace(out)
        shutil.rmtree(folder, ignore_errors=True)
        return out

    def _strangers(self, k):
        return (", second person" if len(self._people(k)) == 1 else "") + ", another person entering the picture, stranger, crowd, film crew, light stand"

    def film_prompt(self, k):
        if not h3_ready(self.draft):
            # LTX films what it reads. "On a tripod" put a stand in the picture, and a close-up with "eye contact" and
            # "at someone out of view" brought in a stranger to look at.
            said, people = self._prompt(k).replace(", at someone out of view", ""), self._people(k)
            said = said.replace("Static locked-off camera on a tripod.", "The camera is fixed: no zoom, no movement.")
            if len(people) == 1:
                who = self._describe(k, people[0])
                said = re.sub(r'"[^"]*"|[^.!?"]*\beye contact\b[^.!?"]*[.!?]', lambda m: m[0] if m[0][0] == '"' else "", said)  # not in what they say
                said += f" {who[0].upper()}{who[1:]} is alone in the picture from beginning to end."
            return said if self._moving(k) else f"{said} The framing stays exactly as in the first frame until the end."
        return (f"{self.look} One continuous take from a single camera position. The framing stays exactly as in the first frame, "
                f"with everyone in view until the end. {self._prompt(k)} No music.")

    @staticmethod
    def encode(folder, talk, seconds, out, h3=None):
        """Turns the filmed frames and their sound into one clip."""
        frames, sound = sorted(folder.glob("f_*.png")), [talk] if talk else sorted(folder.glob("sound*"))
        if len(frames) < seconds * FPS or not sound:
            raise StudioError("The shot came back incomplete.")
        run(["ffmpeg", "-y", "-v", "error", "-framerate", FPS, "-start_number", int(frames[0].stem.split("_")[1]),
             "-i", folder / "f_%05d_.png", "-i", sound[0], "-t", seconds, *(["-vf", SPECKS] if (h3_ready() if h3 is None else h3) else []), "-c:v", "libx264", "-crf", "12",
             "-preset", "slow", "-pix_fmt", "yuv420p", "-af", "aresample=48000,apad", "-ac", "2", "-c:a", "aac",
             "-b:a", "256k", out])

    def parts(self):
        found = []
        for k in range(self.count):
            still, clip = self.work / f"still_{k:03d}.png", self.work / f"shot_{k:03d}.mp4"
            found.append({"still": media(still) if still.exists() else None, "clip": media(clip) if clip.exists() else None,
                          "note": ", ".join(self.notes().get(str(k), []))})
        return found

    def redo(self, k):
        """Gives shot k a fresh take. Other shots are untouched, since each one stands alone."""
        self._next_take(str(k))
        self._note(k, None)
        if (self.work / "voices.json").exists():
            spoken = {key: v for key, v in self._spoken().items() if not key.startswith(f"{k}-")}
            write_json(self.work / "voices.json", spoken)
            for old in (self.work / "voices").glob(f"{k}-*.wav"):
                old.unlink()
        for name in (f"still_{k:03d}.png", f"shot_{k:03d}.mp4", f"still_{k:03d}.best.png", f"shot_{k:03d}.best.mp4"):
            (self.work / name).unlink(missing_ok=True)

    # ---------- automatic checks and retakes ----------

    def notes(self):
        f = self.work / "notes.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}

    def _note(self, k, problems):
        """Remembers what is still wrong with a shot after its retakes, so the app can show it."""
        notes = self.notes()
        notes.pop(str(k), None)
        if problems is not None:
            notes[str(k)] = problems
        self.work.mkdir(parents=True, exist_ok=True)
        write_json(self.work / "notes.json", notes)

    def _looks(self, pictures, cancelled):
        """Problems seen in each picture, for {shot: [pictures]}."""
        found, counted = {k: [] for k in pictures}, {}
        with self._optional(pictures, "count hands"):
            counted = checks.hands({f"{k}/{n}": f for k, files in pictures.items() for n, f in enumerate(files)}, self.staged / "check", cancelled)
        for k, files in pictures.items():
            found[k] = [w for n in range(len(files)) for w in counted.get(f"{k}/{n}", [])]
        with self._optional(pictures, "look at the pictures"), self._reader():
            for k, files in pictures.items():
                if cancelled():
                    raise Cancelled
                wrong = [w for f in files for w in checks.look(f, len(self._people(k)), self._to_camera(k), bool(self.shots[k].get("lines")))]
                order = self._people(k)
                for name, spot in zip(order, {1: [""], 2: ["left", "right"], 3: ["left", "middle", "right"]}.get(len(order), [])):
                    if name not in self.faces:
                        self.faces[name] = checks.describe_person(self.work / f"cast_{list(self.cast).index(name)}.png")
                    seen = checks.describe_person(files[0], spot, self.work / "who")
                    if self.shots[k].get("close"):  # cut off at the chest, a long sleeve looks like a short one
                        seen["sleeves"] = "not visible"
                    wrong += checks.same_person(seen, self.faces[name])
                found[k] = list(dict.fromkeys(wrong + found[k]))
        return found

    @contextmanager
    def _reader(self):
        """The language model is on the graphics card only inside this block."""
        brain.start()
        try:
            yield
        finally:
            brain.stop()

    @contextmanager
    def _optional(self, shots, what):
        """A check that can't run costs a note on the shot, never the film."""
        try:
            yield
        except Cancelled:
            raise
        except StudioError as e:
            log.error("Couldn't %s: %s", what, e)
            self.unchecked.update(shots)

    def _check_stills(self, portraits, cancelled, say):
        """Looks at every opening picture before the slow part, and makes a new one where something is wrong."""
        todo = [k for k in range(self.count) if not (self.work / f"shot_{k:03d}.mp4").exists()]
        best = {}
        for attempt in range(RETAKES + 1):
            if not todo:
                break
            say(f"Checking {len(todo)} opening pictures")
            found = self._looks({k: [self.work / f"still_{k:03d}.png"] for k in todo}, cancelled)
            for k in todo:
                if k not in best or len(found[k]) < len(best[k][0]):
                    keep = self.work / f"still_{k:03d}.best.png"
                    shutil.copyfile(self.work / f"still_{k:03d}.png", keep)
                    best[k] = (found[k], keep)
            todo = [k for k in todo if best[k][0]]
            if attempt < RETAKES:
                for n, k in enumerate(todo, 1):
                    say(f"Remaking opening picture {k + 1}: {', '.join(best[k][0])}")
                    self._next_take(str(k))
                    if any("hands" in w for w in best[k][0]):
                        self._mark("calm", k)
                    (self.work / f"still_{k:03d}.png").unlink()
                    self._still(k, portraits, cancelled)
        for k, (_, keep) in best.items():
            keep.replace(self.work / f"still_{k:03d}.png")

    def _judge(self, ks, cancelled):
        """Watches finished shots. Returns {shot: (problems, score)}; a lower score is better."""
        clips = {k: self.work / f"shot_{k:03d}.mp4" for k in ks}
        folder = self.work / "frames"
        folder.mkdir(exist_ok=True)
        # the middle and near the end: the opening was checked as a still already
        looks = self._looks({k: [checks.frame(c, self.shots[k]["seconds"] * at, folder / f"{k}_{n}.png") for n, at in enumerate((0.5, 0.9))]
                             for k, c in clips.items()}, cancelled)
        # one speaker on screen: do the lips follow the voice?
        with self._optional(clips, "read lips"), self._reader():
            for k, c in clips.items():
                seen = {line["who"] for line in self.shots[k].get("lines", []) if not line.get("offscreen")}
                if len(seen) == 1 and not cancelled():
                    looks[k] = list(looks[k]) + checks.lips(c, self._describe(k, seen.pop()), folder / f"lips_{k}")
        shutil.rmtree(folder, ignore_errors=True)
        found, talking = {}, checks.voices([c for k, c in clips.items() if not self.shots[k].get("lines")])
        for k, c in clips.items():
            cut = checks.jumps(c) + (["somebody talks in a silent shot"] if c in talking else [])  # worse than any single blemish
            # a stranger walking in is worse than a small blemish, and used to win when the other take only had stiff lips
            found[k] = (cut + list(looks[k]), sum(2.5 if "people instead of" in p else 1.0 for p in looks[k]) + 3.0 * len(cut))
        return found

    def _check_clips(self, stills, todo, cancelled, say):
        best, retakes = {}, 0 if self.draft else RETAKES  # a draft is watched and its problems are shown, but nothing is filmed twice
        for attempt in range(retakes + 1):
            if not todo:
                break
            say(f"Watching {len(todo)} finished shots")
            for k, (problems, score) in self._judge(todo, cancelled).items():
                if k not in best or score < best[k][1]:
                    keep = self.work / f"shot_{k:03d}.best.mp4"
                    shutil.copyfile(self.work / f"shot_{k:03d}.mp4", keep)
                    best[k] = (problems, score, keep)
            todo = [k for k in todo if best[k][0]]
            if attempt < retakes:
                for k in todo:
                    say(f"Retaking shot {k + 1}: {', '.join(best[k][0])}")
                    if "somebody talks in a silent shot" in best[k][0]:
                        self._mark("hush", k)
                    self._next_take(f"clip {k}")
                    (self.work / f"shot_{k:03d}.mp4").unlink()
                    self._clip(k, stills[k], cancelled)
        for k, (problems, _, keep) in best.items():
            keep.replace(self.work / f"shot_{k:03d}.mp4")
            unclear = any(v.get("match", 1) < 0.95 for key, v in self._spoken().items() if key.startswith(f"{k}-"))
            self._note(k, problems + (["the words may not match the script"] if unclear else [])
                       + (["not everything could be checked"] if k in self.unchecked else []))

    def run(self, progress=lambda done, total, note=None: None, cancelled=lambda: False):
        if missing():
            raise StudioError("These model files aren't installed yet: " + ", ".join(Path(m).name for m in missing()))
        self.work.mkdir(parents=True, exist_ok=True)
        if any(self.work.glob("shot_*.mp4")) and not (self.work / "voices.json").exists():
            raise StudioError("This one was made with an older version of the app. Make it again from its script to get the new quality.")
        self.staged.mkdir(parents=True, exist_ok=True)
        for kept in [*self.work.glob("still_*.best.png"), *self.work.glob("shot_*.best.mp4")]:  # stopped during a retake: the best take so far counts
            if not (main := kept.with_name(kept.name.replace(".best", ""))).exists():
                kept.replace(main)
        progress(0, self.count)
        with self._timed("portraits"):
            portraits = {n: self._portrait(i, p, cancelled) for i, (n, p) in enumerate(self.cast.items())}
        # All stills first: the image and video models then each load once instead of swapping every shot.
        with self._timed("stills"):
            for k in range(self.count):
                self._still(k, portraits, cancelled)
        checking = self.script.get("check", True) and not brain.missing()
        if checking:
            with self._timed("checking stills"):
                self._check_stills(portraits, cancelled, lambda note: progress(0, self.count, note))
        stills = [self._still(k, portraits, cancelled) for k in range(self.count)]
        with self._timed("voices"):
            self._speak(cancelled, lambda note: progress(0, self.count, note))
        self._fit()
        progress(0, self.count, "Making the background sounds")
        with self._timed("background sounds"):
            self._sounds(cancelled)
        for k in range(self.count):
            progress(k, self.count)
            with self._timed(f"filming shot {k + 1}"):
                self._clip(k, stills[k], cancelled)
        if checking:
            with self._timed("checking shots"):  # includes any retakes
                self._check_clips(stills, [k for k in range(self.count) if str(k) not in self.notes()], cancelled,
                                  lambda note: progress(self.count - 1, self.count, note))
        elif self.script.get("check", True):
            for k in range(self.count):
                self._note(k, ["not checked, because Ollama wasn't running"])
        progress(self.count, self.count)
        with self._timed("joining"):
            return self.assemble()

    def _brightness(self, clip):
        out = run(["ffmpeg", "-v", "error", "-i", clip, "-vf", "fps=2,signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-",
                   "-an", "-f", "null", "-"])
        found = [float(x) for x in re.findall(r"YAVG=([0-9.]+)", out if isinstance(out, str) else getattr(out, "stdout", "") or "")]
        return sum(found) / len(found) if found else None

    def assemble(self):
        """Joins the shots: hard picture cuts inside a scene, a half-second dissolve when the place changes. The sound
        crossfades every time, and brightness is nudged towards the scene's middle value."""
        clips = [self.work / f"shot_{k:03d}.mp4" for k in range(self.count)]
        # "set" groups camera sides of one room, so cutting between them stays a cut and not a dissolve
        places = [" ".join((s.get("set") or s.get("place", "")).split()).lower() for s in self.shots]
        light, graph = [self._brightness(c) for c in clips], []
        for k in range(self.count):
            same = sorted(v for v, p in zip(light, places) if p == places[k] and v)
            gain = min(1.06, max(0.94, same[len(same) // 2] / light[k])) if light[k] and same else 1.0
            # frames shared with the neighbour on each side: 4 for a cut, 12 for a dissolve
            cut_in = k > 0 and places[k] == places[k - 1]
            cut_out = k < self.count - 1 and places[k] == places[k + 1]
            first, last = 2 if cut_in else 0, self.shots[k]["seconds"] * FPS - (2 if cut_out else 0)
            graph.append(f"[{k}:v]trim=start_frame={first}:end_frame={last},setpts=PTS-STARTPTS,"
                         f"lutyuv=y='clip((val-16)*{gain:.4f}+16,16,235)',fps={FPS},settb=1/{FPS},format=yuv420p[v{k}]")
            graph.append(f"[{k}:a]atrim=end={self.shots[k]['seconds']},asetpts=PTS-STARTPTS,aresample=48000[a{k}]")
        video, sound, starts = "v0", "a0", [0]
        length = self.shots[0]["seconds"] * FPS - (2 if self.count > 1 and places[0] == places[1] else 0)
        for k in range(1, self.count):
            cut = places[k] == places[k - 1]
            mine = self.shots[k]["seconds"] * FPS - (2 if cut else 0) - (2 if k < self.count - 1 and places[k] == places[k + 1] else 0)
            if cut:
                starts.append(length - 2)
                graph.append(f"[{video}][v{k}]concat=n=2:v=1:a=0,settb=1/{FPS}[vj{k}]")
                length += mine
            else:
                starts.append(length - 12)
                graph.append(f"[{video}][v{k}]xfade=transition=fade:duration={12 / FPS}:offset={(length - 12) / FPS:.5f},settb=1/{FPS}[vj{k}]")
                length += mine - 12
            graph.append(f"[{sound}][a{k}]acrossfade=d={(4 if cut else 12) / FPS:.5f}:c1=qsin:c2=qsin[aj{k}]")
            video, sound = f"vj{k}", f"aj{k}"
        # the finish: full HD, a touch of sharpening and contrast, slightly muted colour and fine grain, compared side by side
        # with the plain picture and kept because skin still looked natural
        wide, high = (1280, 720) if self.draft else (1920, 1080)
        # grown until it covers the frame, then cut to it: a draft's 1280x704 is lower than 720, the others are higher than their frame
        graph.append(f"[{video}]scale={wide}:{high}:force_original_aspect_ratio=increase:force_divisible_by=2:flags=lanczos,crop={wide}:{high},unsharp=5:5:0.55:5:5:0.0,"
                     "curves=master='0/0 0.25/0.235 0.5/0.5 0.75/0.765 1/1',eq=saturation=0.95,noise=c0s=4:c0f=t+u[film]")
        # laughs start as the line ends and may run on over the cut; each room's own sound lies under all of its shots
        extra, spoken, laughs = [], self._spoken(), 0
        for k, shot in enumerate(self.shots):
            kind, mine = self._laugh_kind(k), [spoken[f"{k}-{i}"]["seconds"] for i in range(len(shot.get("lines", []))) if f"{k}-{i}" in spoken]
            laugh = SOUNDS / f"{kind}_{laughs % 3 + 1}.wav"
            if kind and mine and laugh.exists():
                laughs += 1
                at = starts[k] / FPS + LEAD + sum(mine) + 0.35 * (len(mine) - 1) - 0.3
                extra.append((laugh, [], f"loudnorm=I={-22 if kind == 'big' else -27}:TP=-4,aresample=48000,afade=t=in:d=0.15,afade=t=out:st=2.6:d=1.2,atrim=end=3.8,"
                                         f"adelay={max(0, round(at * 1000))}:all=1"))
        rooms = list(dict.fromkeys(self._room(k) for k in range(self.count)))
        k = 0
        while k < self.count:
            end = k
            while end + 1 < self.count and self._room(end + 1) == self._room(k):
                end += 1
            bed, long = self.work / f"room_{rooms.index(self._room(k))}.wav", ((starts[end + 1] if end + 1 < self.count else length) - starts[k]) / FPS
            if bed.exists():
                extra.append((bed, ["-stream_loop", "-1"], f"loudnorm=I=-44:TP=-9,aresample=48000,atrim=end={long + 0.3:.3f},afade=t=in:d=0.3,afade=t=out:st={long:.3f}:d=0.3,"
                                                           f"adelay={round(starts[k] / FPS * 1000)}:all=1"))
            k = end + 1
        for n, (_, _, chain) in enumerate(extra):
            graph.append(f"[{self.count + n}:a]{chain}[x{n}]")
        graph.append(f"[{sound}]" + "".join(f"[x{n}]" for n in range(len(extra))) + f"amix=inputs={len(extra) + 1}:normalize=0:duration=first[mix]")
        graph.append("[mix]loudnorm=I=-16:TP=-1.5:LRA=11[out]")
        final = self.work / "final.mp4"
        run(["ffmpeg", "-y", "-v", "error", *[x for c in clips for x in ("-i", c)],
             *[x for f, options, _ in extra for x in (*options, "-i", f)], "-filter_complex", ";".join(graph),
             "-map", "[film]", "-map", "[out]", "-c:v", "libx264", "-crf", "17", "-preset", "slow", "-pix_fmt", "yuv420p",
             "-ar", "48000", "-c:a", "aac", "-b:a", "256k", "-metadata", "comment=AI-generated video", "-movflags", "+faststart", final])
        return final
