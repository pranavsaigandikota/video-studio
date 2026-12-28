"""Speaks lines with DramaBox. Runs in DramaBox's own Python.

Input, as a JSON file: {"out": folder, "people": {name: {"audition": prompt or null, "sample": wav or null}},
                        "lines": [{"id": "shot_000", "who": name, "prompt": "A man speaks quietly, \"...\"", "seed": 1}]}
Every person gets one voice sample first, and all their lines are spoken in that voice."""
import gc
import json
import os
import sys
import time
from pathlib import Path

BOX = Path(os.environ.get("DRAMABOX", Path.home() / "Tools" / "dramabox"))
sys.path.insert(0, str(BOX / "db" / "src"))
os.environ.setdefault("GEMMA_DIR", str(BOX / "w" / "gemma"))
import inference_server as box_code  # noqa: E402
import torch  # noqa: E402

job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
wanted = [p["audition"] for p in job["people"].values() if not p.get("sample")] + [line["prompt"] for line in job["lines"]]
RealEncoder = box_code.PromptEncoder


class ReadFirst:
    """Reads every prompt up front, then frees the text model. Both models together overflow a 16 GB card."""
    def __init__(self, **options):
        real, self.known = RealEncoder(**options), {}
        with torch.inference_mode():
            for prompt in dict.fromkeys(wanted):
                self.known[prompt] = real([prompt, box_code.DEFAULT_NEG], streaming_prefetch_count=None)
        del real
        gc.collect()
        torch.cuda.empty_cache()
        print(f"read {len(self.known)} prompts, {torch.cuda.memory_allocated() / 1e9:.1f} GB still in use", flush=True)

    def __call__(self, prompts, **_):
        return self.known[prompts[0]][:len(prompts)]


box_code.PromptEncoder = ReadFirst
out = Path(job["out"])
out.mkdir(parents=True, exist_ok=True)
began = time.time()
box = box_code.TTSServer(checkpoint=str(BOX / "w" / "dramabox-dit-v1.safetensors"), full_checkpoint=str(BOX / "w" / "dramabox-audio-components.safetensors"),
                gemma_root=str(BOX / "w" / "gemma"), compile_model=False)
print(f"ready {time.time() - began:.0f}s", flush=True)
samples = {}
for i, (name, p) in enumerate(job["people"].items()):
    samples[name] = p.get("sample") or p.get("file") or str(out / f"voice_{i}.wav")
    if not Path(samples[name]).exists():
        box.generate_to_file(p["audition"], samples[name], seed=p.get("seed", 42), denoise_ref=False)
        print(f"voice {name} {time.time() - began:.0f}s", flush=True)
for line in job["lines"]:
    target = out / f"{line['id']}.wav"
    if not target.exists():
        box.generate_to_file(line["prompt"], str(target), voice_ref=samples[line["who"]], seed=line.get("seed", 42), denoise_ref=False,
                             cfg_scale=line.get("cfg", 2.5))
        print(f"line {line['id']} {time.time() - began:.0f}s", flush=True)
