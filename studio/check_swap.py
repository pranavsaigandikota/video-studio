"""Quick checks for the swap engine: segment maths, sizing, trimming, and finding the right person."""
import sys, time
from pathlib import Path
import swap
for n in (1, 81, 82, 157, 158, 720):
    c = swap.segment_count(n); covered = swap.SEGMENT + swap.STEP * (c - 1)
    assert covered >= n and (c == 1 or covered - swap.STEP < n), (n, c)
assert swap.fit(1920, 1080, "512p") == (896, 512) and swap.fit(1080, 1920, "512p") == (512, 896)
print("segment maths and sizing OK")
s = swap.ROOT / "samples"
j = swap.SwapJob("check", s / "girl_eats_apple.mp4", s / "asian_model_in_white_clothes.png", "girl", seconds=4)
print("source", j.info, "->", j.size, "frames", j.frames, "segments", j.count)
t = time.time(); photo, full = j.prepare()
n = int(swap.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", full]).strip().strip(","))
want = swap.SEGMENT + swap.STEP * (j.count - 1)
print("driving frames", n, "expected", want); assert n == want
files = j.preview(); print("mask frames", len(files), "in %.0f s" % (time.time() - t)); print(files[0])
