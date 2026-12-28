"""Looks at and listens to finished shots, the way an editor would, and says which ones need another take."""
import difflib
import json
import logging
import re
import shutil
import subprocess
from pathlib import Path

import brain
from engine import INPUT, NO_WINDOW, ROOT, StudioError, clean_env, node, render, run, seconds_of

log = logging.getLogger("studio.checks")

EARS = ROOT / "tools" / "ears" / "Scripts" / "python.exe"
VIEW = {
    "type": "object", "required": ["people", "count", "same_person_twice", "looking_into_lens", "mouth_covered"],
    "properties": {"people": {"type": "array", "items": {"type": "string"}}, "count": {"type": "integer"},
                   "same_person_twice": {"type": "boolean"}, "looking_into_lens": {"type": "boolean"}, "mouth_covered": {"type": "boolean"}}}
QUESTION = ("Inspect this film frame carefully. List every person, including blurred people at the edges, people seen from behind and people in the "
            "background: for each, where they are, hair, beard, clothes. Then count them. same_person_twice: true if two of them have the same hair, "
            "beard and clothes. looking_into_lens: true only if someone's eyes point straight at the viewer. mouth_covered: true "
            "only if a hand or an object is held in front of someone's mouth.")


EYES = ROOT / "tools" / "eyes" / "Scripts" / "python.exe"
WHERE = {"type": "object", "required": ["x", "y"], "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}}


def lips(clip, who, folder):
    """Says whether the speaker's mouth moves with the voice. `who` describes the speaker. Call between brain.start() and brain.stop()."""
    if not EYES.exists():
        return []
    folder.mkdir(parents=True, exist_ok=True)
    done = subprocess.run([str(EYES), str(ROOT / "studio" / "eyes.py"), str(clip), str(folder)], capture_output=True, text=True, encoding="utf-8",
                          env=clean_env(), creationflags=NO_WINDOW)
    if done.returncode:  # a check that can't run must not fail the film, but it must not go unnoticed either
        log.error("The lip check stopped on %s: %s", clip, (done.stderr.strip().splitlines() or ["no message"])[-1])
    faces = [f for f in (json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")) if f["sure"] > 0.8]
    if not faces:
        return []  # nobody's face can be seen well enough to judge, for instance from behind
    spot = brain.ask(f"Find the face of {who}. Answer with the centre of that face: x from 0 (left edge) to 1000 (right edge), "
                     "y from 0 (top) to 1000 (bottom).", WHERE, pictures=[frame(clip, seconds_of(clip) / 2, folder / "middle.png")], temperature=0)
    face = min(faces, key=lambda f: abs(f["x"] - spot["x"] / 1000))
    if abs(face["x"] - spot["x"] / 1000) > 0.2:
        return []
    # while speaking, a mouth should look clearly different from the silent pictures of it (measured: 1.5 to 3.7 times on good
    # shots, 0.7 to 0.8 on shots where the lips stayed shut)
    return ["the speaker's lips hardly move"] if face["speaking"] < 1.15 * face["resting"] else []


def hands(pictures, folder, cancelled=lambda: False):
    """Counts hands with SAM 3.1, which also finds the ones a language model overlooks. `pictures` is {name: path}; returns {name: problems}.
    Every hand belongs to the person it touches, so three hands on one person count even when somebody else shows only one."""
    import numpy as np
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    where = folder.relative_to(INPUT).as_posix()
    g = {"sam": node("CheckpointLoaderSimple", ckpt_name="sam3.1_multiplex_fp16.safetensors")}
    for what, most in (("person", 8), ("hand", 16)):
        g[what] = node("CLIPTextEncode", clip=["sam", 1], text=f"{what}:{most}")
    for n, path in enumerate(pictures.values()):
        shutil.copyfile(path, folder / f"hands_{n}.png")
        g[f"img{n}"] = node("LoadImage", image=f"{where}/hands_{n}.png")
        for what in ("person", "hand"):
            g[f"{what}{n}"] = node("SAM3_Detect", model=["sam", 0], image=[f"img{n}", 0], conditioning=[what, 0], threshold=0.5,
                                   refine_iterations=0, individual_masks=True)
            g[f"{what}{n}i"] = node("MaskToImage", mask=[f"{what}{n}", 0])
            # the picture itself goes last, so there is something to save even when nothing was found
            g[f"{what}{n}b"] = node("ImageBatch", image1=[f"{what}{n}i", 0], image2=[f"img{n}", 0])
            g[f"{what}{n}s"] = node("SaveImage", images=[f"{what}{n}b", 0], filename_prefix=f"{where}/hands/{what}_{n}")
    files, found = render(g, cancelled), {}
    for n, name in enumerate(pictures):
        cut = {what: [np.asarray(Image.open(f).convert("L").resize((480, 272))) > 127
                      for f in sorted(f for f in files if f.name.startswith(f"{what}_{n}_"))[:-1]] for what in ("person", "hand")}
        single = []
        for h in sorted(cut["hand"], key=lambda m: -m.sum()):  # one hand found twice counts once
            if h.sum() >= 12 and not any((h & o).sum() > 0.5 * h.sum() for o in single):
                single.append(h)
        owned = [0] * len(cut["person"])
        for h in single:
            wide = np.zeros_like(h)  # a little wider than the hand, so it touches its wrist
            for dy in range(-4, 5, 2):
                for dx in range(-4, 5, 2):
                    wide |= np.roll(h, (dy, dx), (0, 1))
            touch = [(wide & p).sum() for p in cut["person"]]
            if touch and max(touch):
                owned[int(np.argmax(touch))] += 1
        found[name] = ([f"a person with {max(owned)} hands"] if owned and max(owned) > 2 else [])
        # Hands that touch nobody are not reported: in a test on 33 pictures that rule caught one floating hand and
        # wrongly failed three clean pictures. The three-hands rule caught 5 of 6 with no false alarm on 102.
        found[name + "_seen"] = owned
    for f in files:
        f.unlink(missing_ok=True)
    return found


SMALL = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen "
         "nineteen").split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def number(n):
    return SMALL[n] if n < 20 else TENS[n // 10 - 2] + (" " + SMALL[n % 10] if n % 10 else "")


def plain(text):
    """Words only. The speech checker writes "10" for a spoken "ten", which once had a perfect line recorded three times."""
    text = re.sub(r"(?<![\d.,:])\d{1,2}(?![\d:]|[.,]\d)", lambda m: f" {number(int(m.group()))} ", text.lower().replace("-", " "))
    return re.sub(r"[^a-z0-9 ]", "", text).split()


def voices(clips):
    """The clips without lines in which somebody can be heard talking all the same. The video model makes the sound of those shots
    itself, and once had a woman mumble at full volume in a silent moment."""
    try:
        heard = listen(clips) if clips else {}
    except StudioError as e:  # everything is filmed by now, so a broken check must not cost the film
        log.error("Silent shots weren't checked for voices: %s", e)
        return set()
    # measured with evaluate.py: words "heard" in room sounds stand out by 2.6 dB at most, real voices by 6.6 dB or more
    return {c for c in clips if (h := heard.get(str(c))) and plain(h["text"]) and h["pitch"] and h.get("stands_out", 0) >= 5}


def only(wanted, words):
    """Where the wanted words are inside a take that also has stray ones: start, end, and the pauses before and after them.
    None when the words themselves are wrong, or when a stray word runs straight into them and can't be cut off cleanly."""
    heard, want = [(t, a, b) for w, a, b in words for t in plain(w)], plain(wanted)
    for i in range(len(heard) - len(want), -1, -1):
        if want and [t for t, _, _ in heard[i:i + len(want)]] == want:
            start, end, j = heard[i][1], heard[i + len(want) - 1][2], i + len(want)
            before = start - heard[i - 1][2] if i else 9
            after = heard[j][1] - end if j < len(heard) else 9
            return (start, end, before, after) if min(before, after) >= 0.2 else None
    return None


def see(picture):
    """What the language model sees in one picture, before anything is judged."""
    return brain.ask(QUESTION, VIEW, pictures=[Path(picture)], temperature=0)


def look(picture, expected, lens_ok, speaks=False):
    """Problems visible in one picture."""
    seen, wrong = see(picture), []
    if seen["count"] != expected:
        wrong.append(f"{seen['count']} people instead of {expected}")
    elif seen["same_person_twice"] and expected > 1:
        wrong.append("the same person twice")
    if seen["looking_into_lens"] and not lens_ok:
        wrong.append("someone looks into the camera")
    if seen["mouth_covered"] and speaks:
        wrong.append("a covered mouth")
    return wrong


SKIN, HAIR = ["pale", "light", "olive", "brown", "dark brown"], ["black", "brown", "blond", "red", "grey", "none"]
PERSON = {"type": "object", "required": ["skin", "hair", "sleeves"], "properties": {
    "skin": {"type": "string", "enum": SKIN + ["not visible"]}, "hair": {"type": "string", "enum": HAIR + ["not visible"]},
    "sleeves": {"type": "string", "enum": ["short", "long", "none", "not visible"]}}}


def describe_person(picture, spot="", folder=None):
    """Skin, hair and sleeves of the largest person on one side. The model isn't told who it should be: shown a portrait to compare
    with, it called a light-skinned man seen from behind the same as a Black man."""
    from PIL import Image
    if spot:
        folder.mkdir(parents=True, exist_ok=True)
        img, cut = Image.open(picture).convert("RGB"), folder / f"who_{Path(picture).stem}_{spot}.png"
        left, right = {"left": (0, 0.5), "right": (0.5, 1), "middle": (0.25, 0.75)}[spot]
        img.crop((int(img.width * left), 0, int(img.width * right), img.height)).save(cut)
        picture = cut
    return brain.ask("Look at the largest person in this picture, who may be out of focus or seen from behind. Look at the skin of the face, ear or neck. "
                     "Give the skin tone, the hair colour, and the length of the sleeves of the outermost garment.", PERSON, pictures=[Path(picture)], temperature=0)


def same_person(seen, meant):
    """Only clear differences count, because light and focus change how people look."""
    wrong = []
    if seen["skin"] in SKIN and meant["skin"] in SKIN and abs(SKIN.index(seen["skin"]) - SKIN.index(meant["skin"])) >= 2:
        wrong.append("a person with the wrong skin tone")
    near = ({"black", "brown"}, {"brown", "blond"}, {"brown", "red"}, {"blond", "grey"}, {"blond", "red"})  # light alone can do this
    both = {seen["hair"], meant["hair"]}
    if "not visible" not in both and len(both) > 1 and both not in near:
        wrong.append("a person with the wrong hair")
    if {seen["sleeves"], meant["sleeves"]} == {"short", "long"}:
        wrong.append("a person with the wrong sleeves")
    return wrong


def frame(clip, second, out):
    run(["ffmpeg", "-y", "-v", "error", "-ss", second, "-i", clip, "-frames:v", "1", out])
    return out


def jumps(clip):
    """A shot is one take. A sudden change of the whole picture means the video model cut to another view.
    Measured on six shots: steady ones stay under 0.006, the one with a cut reached 0.47."""
    out = run(["ffmpeg", "-v", "error", "-i", clip, "-vf", "scale=320:-2,select='gte(scene,0.1)',metadata=print:file=-", "-f", "null", "-"])
    return ["the picture jumps to another view"] if "scene_score" in str(out) else []


def listen(clips):
    """Words, timing and pitch for each clip, keyed by path."""
    if not EARS.exists():
        return {}
    env = clean_env(HF_HUB_OFFLINE="1", PYTHONNOUSERSITE="1", PYTHONUTF8="1")
    done = subprocess.run([str(EARS), str(ROOT / "studio" / "ears.py"), *map(str, clips)], capture_output=True, text=True, encoding="utf-8",
                          env=env, creationflags=NO_WINDOW)
    if done.returncode:
        raise StudioError("The speech check stopped: " + (done.stderr.strip().splitlines() or ["no message"])[-1][:200])
    return {d["file"]: d for d in map(json.loads, done.stdout.splitlines())}


def words_match(wanted, heard):
    return difflib.SequenceMatcher(None, plain(wanted), plain(heard)).ratio()
