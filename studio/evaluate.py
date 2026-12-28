"""Measures how well the automatic checks catch bad shots, and how often they fail a good one.

    python evaluate.py cuts lips voices words      planted faults: a fault is put into real footage, so the right answer is known
    python evaluate.py pictures hands people       pictures labelled by eye (labels.json), and people swapped on purpose
    python evaluate.py show                        prints the table

It uses the checks exactly as a film does. The pictures and clips come from films made on this computer and aren't published.
Results go to docs/evaluation.json, with every mistake listed by name.
"""
import json
import math
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import brain  # noqa: E402
import checks  # noqa: E402
import engine  # noqa: E402
import scene  # noqa: E402

FILMS = engine.OUTPUT / "studio"
WORK = FILMS / "bench" / "evaluation"
RESULTS = engine.ROOT / "docs" / "evaluation.json"
LABELS = json.loads((Path(__file__).resolve().parent / "labels.json").read_text(encoding="utf-8"))
H3_FILMS = ("20261226-234805-0b5d", "20261227-041607-26d1", "20261227-105324-2f26", "20261227-135017-73f4")


def picture(name):
    return next(p for p in (FILMS / name, FILMS / "bench" / name) if p.exists())


def film(job_id):
    script = json.loads((FILMS / job_id / "job.json").read_text(encoding="utf-8"))["settings"]["script"]
    job = scene.SceneJob(job_id, script)
    job._fit()
    return job


def range95(right, n):
    """Wilson's interval: what the true rate could be, given how few cases there are."""
    if not n:
        return None
    p, z = right / n, 1.96
    middle, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return [round((middle - half) / (1 + z * z / n), 2), round((middle + half) / (1 + z * z / n), 2)]


def score(name, what, cases):
    """`cases` is a list of (name, is really bad, was flagged)."""
    bad, good = [c for c in cases if c[1]], [c for c in cases if not c[1]]
    caught, alarms = sum(c[2] for c in bad), sum(c[2] for c in good)
    result = {"what": what, "bad": len(bad), "caught": caught, "caught_range": range95(caught, len(bad)), "good": len(good), "false_alarms": alarms,
              "false_alarm_range": range95(alarms, len(good)), "missed": [c[0] for c in bad if not c[2]], "wrongly_failed": [c[0] for c in good if c[2]]}
    old = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}
    old[name] = result
    RESULTS.parent.mkdir(exist_ok=True)
    engine.write_json(RESULTS, old, indent=1)
    print(f"{name}: caught {caught} of {len(bad)}, false alarms {alarms} of {len(good)}; missed {result['missed']}; wrongly failed {result['wrongly_failed']}", flush=True)


def ffmpeg(*args):
    engine.run(["ffmpeg", "-y", "-v", "error", *args])


def spread(f, items, workers=4):
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(f, items))


# ---------- planted faults ----------

def cuts():
    """A clip that switches to the next shot of the same film partway: same room and people, so the hardest kind of cut."""
    clips = sorted(FILMS.glob("2026*/shot_???.mp4"))
    pairs = [(a, b) for a, b in zip(clips, clips[1:]) if a.parent == b.parent]

    def splice(pair):
        a, b = pair
        out = WORK / f"cut_{a.parent.name[-4:]}_{a.stem[-1]}{b.stem[-1]}.mp4"
        ffmpeg("-i", a, "-i", b, "-filter_complex", "[0:v]trim=end_frame=48,setpts=PTS-STARTPTS[x];[1:v]trim=start_frame=48,setpts=PTS-STARTPTS[y];[x][y]concat=n=2:v=1",
               "-an", "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", out)
        return out
    planted = spread(splice, pairs)
    found = spread(lambda c: bool(checks.jumps(c)), planted + clips)
    score("cuts", "a sudden cut inside a shot", [(f"{c.parent.name[-4:]}/{c.name}", c in planted, f) for c, f in zip(planted + clips, found)])


def lips():
    """Lips that stay shut while the voice goes on: the quiet start of the same shot, played back and forth under its own sound."""
    cases = []
    for job in map(film, H3_FILMS):
        for k, shot in enumerate(job.shots):
            who = {line["who"] for line in shot.get("lines", []) if not line.get("offscreen")}
            if len(who) == 1:
                clip, shut = job.work / f"shot_{k:03d}.mp4", WORK / f"shut_{job.id[-4:]}_{k}.mp4"
                ffmpeg("-i", clip, "-filter_complex", "[0:v]trim=end_frame=12,split[a][b];[b]reverse[r];[a][r]concat=n=2:v=1,loop=loop=-1:size=24,"
                       f"setpts=N/{scene.FPS}/TB,trim=end_frame={shot['seconds'] * scene.FPS}[v]", "-map", "[v]", "-map", "0:a", "-c:a", "copy",
                       "-c:v", "libx264", "-crf", "14", "-preset", "veryfast", shut)
                name = job._describe(k, who.pop())
                cases += [(clip, name, False), (shut, name, True)]
    brain.start()
    try:
        found = spread(lambda c: bool(checks.lips(c[0], c[1], WORK / f"lips_{c[0].parent.name[-4:]}_{c[0].stem}")), cases)
    finally:
        brain.stop()
    score("lips", "lips that stay shut while the voice speaks", [(f"{c[0].parent.name[-4:]}/{c[0].name}", c[2], f) for c, f in zip(cases, found)])


def lines():
    """Every recorded line of the four films, with its words."""
    return [(job.work / "voices" / v["file"], job.shots[int(key.split("-")[0])]["lines"][int(key.split("-")[1])]["text"], job)
            for job in map(film, H3_FILMS) for key, v in job._spoken().items()]


def heard(files):
    parts = [files[n::4] for n in range(4)]
    return {k: v for found in spread(lambda p: checks.listen(p) if p else {}, parts) for k, v in found.items()}


def voices():
    """A voice in the sound of a silent shot, at normal and at low volume. Room sounds and audience laughter have to pass."""
    quiet = sorted(FILMS.glob("2026*/room_*.wav")) + sorted(scene.SOUNDS.glob("*.wav"))
    quiet += [job.work / f"shot_{k:03d}.mp4" for job in map(film, H3_FILMS) for k, s in enumerate(job.shots) if not s.get("lines")]
    rooms, jobs = sorted(FILMS.glob("2026*/room_*.wav")), []
    for n, (file, _, job) in enumerate(lines()):
        for loud in (-20, -35):
            jobs.append((file, rooms[n % len(rooms)], loud, WORK / f"talk_{job.id[-4:]}_{file.stem}_{-loud}.wav"))
    spread(lambda j: ffmpeg("-i", j[0], "-stream_loop", "-1", "-i", j[1], "-filter_complex",
                            f"[0:a]loudnorm=I={j[2]}:TP=-2,adelay=600:all=1,apad=pad_dur=1[v];[1:a]loudnorm=I=-44:TP=-9[r];[v][r]amix=inputs=2:normalize=0:duration=first",
                            "-ar", "48000", j[3]), jobs)
    talking = [j[3] for j in jobs]
    parts = [(talking + quiet)[n::4] for n in range(4)]
    found = set().union(*spread(checks.voices, parts))
    talking += [FILMS / n for n in LABELS["mumbling"]]
    score("voices", "somebody talking in a silent shot", [(f"{c.parent.name[-4:]}/{c.name}", c in talking, c in found) for c in dict.fromkeys(talking + quiet)])


def words():
    """One word of the script changed, so the recording no longer says it, and two recordings that really had stray words."""
    mine, cases = lines(), []
    said = heard([f for f, _, _ in mine])
    other = ["yellow", "seven", "garden", "never", "window"]
    for n, (file, text, job) in enumerate(mine):
        parts = text.split()
        for at in sorted({0, len(parts) // 2, len(parts) - 1}):
            wrong = " ".join(parts[:at] + [other[(n + at) % len(other)]] + parts[at + 1:])
            cases.append((f"{job.id[-4:]}/{file.stem} word {at + 1}", True, checks.words_match(wrong, said[str(file)]["text"]) < 0.95))
        cases.append((f"{job.id[-4:]}/{file.stem}", f"{job.id}/{file.stem}" in LABELS["stray_words"], checks.words_match(text, said[str(file)]["text"]) < 0.95))
    score("words", "one wrong word in a spoken line", cases)


# ---------- labelled pictures ----------

def pictures():
    """How many people there are, whether one is there twice, and whether somebody looks into the lens."""
    todo = {n: x for n, x in LABELS["pictures"].items() if x}
    brain.start()
    try:
        seen = {n: checks.see(picture(n)) for n in todo}
    finally:
        brain.stop()
    engine.write_json(WORK / "seen.json", seen, indent=1)
    counted = [(n, seen[n]["count"], x["people"]) for n, x in todo.items() if "people" in x]
    right = sum(a == b for _, a, b in counted)
    print(f"people counted right: {right} of {len(counted)}", [c for c in counted if c[1] != c[2]])
    # An unexpected person is a fault when the script asks for one less than there really are.
    score("people", "more or fewer people than the script asks for", [(f"{n} ({have} there, {have + d} asked)", bool(d), seen[n]["count"] != have + d)
                                                                      for n, x in todo.items() if (have := x.get("people")) for d in (0, -1)])
    score("twice", "the same person twice", [(n, x["twice"], seen[n]["same_person_twice"]) for n, x in todo.items() if "twice" in x])
    score("lens", "somebody looking into the camera", [(n, x["lens"], seen[n]["looking_into_lens"]) for n, x in todo.items() if "lens" in x])


def hands():
    todo = {n: x["third_hand"] for n, x in LABELS["pictures"].items() if "third_hand" in x}
    names, found = list(todo), {}
    for at in range(0, len(names), 20):
        found |= checks.hands({n: picture(n) for n in names[at:at + 20]}, engine.INPUT / "studio" / "bench" / "check")
    score("hands", "a person with three hands", [(n, bad, bool(found[n])) for n, bad in todo.items()])


def people():
    """Somebody who isn't the cast member the script asks for: found by eye, and by comparing with the other person in the picture."""
    cases, sides = [], {1: [""], 2: ["left", "right"], 3: ["left", "middle", "right"]}
    brain.start()
    try:
        for job_id in dict.fromkeys(n.split("/")[0] for n in LABELS["pictures"] if n.startswith("2026")):
            job, looks = film(job_id), {}
            for name, x in LABELS["pictures"].items():
                at = re.search(r"_(\d+)", Path(name).name)
                if not at or not name.startswith(job_id) or x.get("twice") or (k := int(at.group(1))) >= job.count:
                    continue
                order = job._people(k)
                if x.get("people") != len(order) or not order:
                    continue
                for who in order:
                    if who not in looks:
                        looks[who] = checks.describe_person(job.work / f"cast_{list(job.cast).index(who)}.png")
                for n, (who, spot) in enumerate(zip(order, sides[len(order)])):
                    seen = checks.describe_person(picture(name), spot, WORK / "who")
                    if job.shots[k].get("close"):
                        seen["sleeves"] = "not visible"
                    wrong = n in LABELS["wrong_person"].get(name, [])
                    cases.append((f"{name} {who}", wrong, bool(checks.same_person(seen, looks[who]))))
                    for other in order:
                        if other != who and not wrong:
                            cases.append((f"{name} {who} instead of {other}", True, bool(checks.same_person(seen, looks[other]))))
    finally:
        brain.stop()
    score("person", "the wrong person in a role", cases)


def show():
    for name, r in json.loads(RESULTS.read_text(encoding="utf-8")).items():
        print(f"| {r['what']} | {r['caught']} of {r['bad']} | {r['false_alarms']} of {r['good']} |")


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    for part in sys.argv[1:] or ["show"]:
        {"cuts": cuts, "lips": lips, "voices": voices, "words": words, "pictures": pictures, "hands": hands, "people": people, "show": show}[part]()
