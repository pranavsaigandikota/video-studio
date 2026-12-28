"""A quick look at the swap engine on the real graphics card: trimming, and finding the right person. The maths is in tests/.

    python check_swap.py clip.mp4 photo.png "the woman in the red coat"
"""
import sys
import time
from pathlib import Path

import engine
import swap
clip, photo, who = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
j = swap.SwapJob("check", clip, photo, who, seconds=4)
print("source", j.info, "->", j.size, "frames", j.frames, "segments", j.count)
t = time.time(); photo, full = j.prepare()
n = int(engine.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", full]).strip().strip(","))
want = swap.SEGMENT + swap.STEP * (j.count - 1)
print("driving frames", n, "expected", want); assert n == want
files = j.preview(); print("mask frames", len(files), "in %.0f s" % (time.time() - t)); print(files[0])
