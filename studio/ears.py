"""Listens to clips. Runs in its own Python (tools/ears), so its packages stay away from ComfyUI's.
Prints one JSON line per file: the words heard, when they were said, and the speaker's typical pitch."""
import json
import subprocess
import sys

import librosa
import numpy as np
from faster_whisper import WhisperModel

model = WhisperModel("small.en", device="cpu", compute_type="int8", local_files_only=True)
for path in sys.argv[1:]:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout
    sound = np.frombuffer(raw, np.float32).copy()
    words = [w for s in model.transcribe(sound, word_timestamps=True)[0] for w in s.words] if len(sound) else []
    found = {"file": path, "text": "".join(w.word for w in words).strip(), "start": None, "end": None, "pitch": None,
             "words": [[w.word.strip(), round(float(w.start), 2), round(float(w.end), 2)] for w in words]}
    if words:
        pitch, voiced, _ = librosa.pyin(sound, fmin=65, fmax=400, sr=16000)
        t = librosa.times_like(pitch, sr=16000)
        speaking = voiced & np.any([(t >= w.start) & (t <= w.end) for w in words], axis=0)
        found.update(start=round(float(words[0].start), 2), end=round(float(words[-1].end), 2),
                     pitch=round(float(np.nanmedian(pitch[speaking]))) if speaking.any() else None)
        # how far the words stand out from the rest of the sound, in dB: words "heard" in the hum of a room don't
        level = 10 * np.log10(np.convolve(sound ** 2, np.ones(1600) / 1600, "same")[::160] + 1e-9)
        at = np.arange(len(level)) / 100
        said = np.any([(at >= w.start) & (at <= w.end) for w in words], axis=0)
        found["stands_out"] = round(float(np.percentile(level[said], 90) - np.median(level)), 1) if said.any() else 0
    print(json.dumps(found), flush=True)
