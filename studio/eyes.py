"""Cuts out every face in a clip at the loudest and the quietest moments of the speech, for the lip check.
Usage: eyes.py clip.mp4 out_folder. Prints one line of JSON per face: {"x", "size", "sheet"}. In each sheet the top row is
taken while the voice is loud and the bottom row while it is silent."""
import json
import pathlib
import subprocess
import sys

import cv2
import numpy as np

MODEL, EACH, TILE = pathlib.Path(sys.executable).parent.parent / "yunet.onnx", 6, 300


def spread(which, loudness, want):
    """Up to `want` frames from `which`, taken from different parts of the clip, each the loudest (or quietest) of its part."""
    return [max(part, key=lambda i: loudness[i]) for part in np.array_split(which, want) if len(part)]


def apart(a, b):
    """How different the mouth and chin look in two cut-outs, after sliding one a little to line them up."""
    a, best = a[110:290, 60:240], 255.0
    for dy in range(-10, 11, 5):
        for dx in range(-10, 11, 5):
            best = min(best, float(np.abs(a - b[110 + dy:290 + dy, 60 + dx:240 + dx]).mean()))
    return best


def main(path, out):
    cap, frames, seen = cv2.VideoCapture(path), [], []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        frames.append(f)
    n, (tall, wide) = len(frames), frames[0].shape[:2]
    find = cv2.FaceDetectorYN.create(str(MODEL), "", (wide, tall), 0.6, 0.3, 50)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "24000", "-f", "f32le", "-"], capture_output=True).stdout
    a = np.frombuffer(raw, np.float32)[:n * 1000]
    a = np.pad(a, (0, n * 1000 - len(a)))
    loud = 20 * np.log10(np.sqrt((a.reshape(n, 1000) ** 2).mean(1)) + 1e-6)
    talk = loud > max(loud.max() - 14, -50)
    calm = loud < loud.max() - 30
    if talk.sum() < EACH or calm.sum() < 3:
        return
    picks = spread(np.flatnonzero(talk), loud, EACH), spread(np.flatnonzero(calm), -loud, EACH)
    tracks = []
    for i in sorted({*picks[0], *picks[1]}):
        found = find.detect(frames[i])[1]
        for x, y, w, h, *marks, sure in ([] if found is None else found):
            if h < 40:
                continue
            mx, my = (marks[6] + marks[8]) / 2, (marks[7] + marks[9]) / 2  # between the corners of the mouth
            mine = next((t for t in tracks if abs(t["x"] - mx) < 1.2 * w and abs(t["y"] - my) < h), None)
            if mine is None:
                mine = {"at": {}, "sure": []}
                tracks.append(mine)
            mine["x"], mine["y"], mine["size"] = float(mx), float(my), float(h)
            mine["sure"].append(float(sure))
            mine["at"][i] = (mx, my, 0.36 * h)
    tracks = [t for t in tracks if np.mean(t["sure"]) > 0.7]  # a fist can look a little like a face
    for number, t in enumerate(tracks):
        rows, grey = [], []
        for pick in picks:
            tiles = []
            for i in pick:
                tile = np.zeros((TILE, TILE, 3), np.uint8)
                if i in t["at"]:
                    x, y, half = t["at"][i]
                    crop = frames[i][max(0, int(y - half)):int(y + half), max(0, int(x - half)):int(x + half)]
                    if crop.size:
                        tile = cv2.resize(crop, (TILE, TILE), interpolation=cv2.INTER_CUBIC)
                tiles.append(tile)
            grey.append([cv2.GaussianBlur(cv2.cvtColor(tile, cv2.COLOR_BGR2GRAY), (7, 7), 0).astype(np.float32) for tile in tiles if tile.any()])
            tiles += [np.zeros((TILE, TILE, 3), np.uint8)] * (EACH - len(tiles))
            rows.append(np.hstack(tiles))
        if sum(i in t["at"] for i in picks[0]) < 3:
            continue
        if len(grey[1]) < 2:
            continue
        # a speaking mouth looks different from every silent picture of it; a shut one looks like them
        speaking = float(np.median([min(apart(a, b) for b in grey[1]) for a in grey[0]]))
        resting = float(np.median([min(apart(a, b) for j, b in enumerate(grey[1]) if j != i) for i, a in enumerate(grey[1])]))
        sheet = pathlib.Path(out) / f"face_{number}.png"
        cv2.imwrite(str(sheet), np.vstack([rows[0], np.full((14, EACH * TILE, 3), 255, np.uint8), rows[1]]))
        print(json.dumps({"x": round(t["x"] / wide, 3), "size": round(t["size"] / tall, 3), "sure": round(float(np.mean(t["sure"])), 2), "speaking": round(speaking, 1), "resting": round(resting, 1), "sheet": str(sheet)}), flush=True)


main(sys.argv[1], sys.argv[2])
