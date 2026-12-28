"""Turns a plain idea into a full shooting script.

The language model only supplies the story: people, rooms, lines and small actions. The camera work is decided here,
by rule, because these are the choices that were tested: people keep their side of the room, look at each other and
not at the lens, each camera side has its own background, and whoever is filmed from behind is described in words.
"""
import json
import re
from pathlib import Path

import brain
from engine import StudioError

WORDS_PER_SECOND = 2.3
LONGEST_LINE = 16  # words. Longer lines get rushed inside one shot.
MAX_SECONDS = 180

TEXT = {"type": "string"}


def obj(**props):
    return {"type": "object", "properties": props, "required": list(props)}


STORY = obj(
    title=TEXT, kind={"type": "string", "enum": ["sitcom", "drama", "thriller", "advert", "documentary", "other"]},
    laughs={"type": "boolean"}, delivery=TEXT,
    cast={"type": "array", "minItems": 1, "maxItems": 4, "items": obj(
        sex={"type": "string", "enum": ["woman", "man"]}, name=TEXT, age={"type": "integer"}, build_and_face=TEXT, skin=TEXT, hair=TEXT, clothes=TEXT, voice=TEXT)},
    scenes={"type": "array", "minItems": 1, "maxItems": 6, "items": obj(
        room=TEXT, posture={"type": "string", "enum": ["sitting", "standing"]}, surfaces=TEXT, whole_room=TEXT, wall_one=TEXT, wall_two=TEXT, wall_three=TEXT, light=TEXT, background_sound=TEXT, objects=TEXT,
        beats={"type": "array", "minItems": 2, "maxItems": 14, "items": obj(speaker=TEXT, line=TEXT, how=TEXT, talking_to=TEXT, small_action=TEXT, new_object=TEXT, sound_after=TEXT,
            laugh={"type": "string", "enum": ["none", "chuckle", "big"]})})},
)

SYSTEM = """You are an experienced screenwriter. You turn a short idea into a script that can be filmed with a small cast.

Story
- Follow the idea exactly. If it gives lines, names or places, use them word for word.
- Give it a clear start, a turn, and an ending that lands. Every line must answer or push against the one before it.
- Use only facts that are in the idea or that you show. The first line must make clear, to somebody who has not read the idea, what the matter is.
- Write how people really talk: short, plain, specific. No speeches, no explaining feelings, no greetings, no puns unless asked for.
- Comedy comes from what each person wants and how sure they are of it. End the scene on its funniest line.
- Original people and settings only. If the idea names a famous person, or a character from an existing show or film,
  write a new person with a different name, job, looks and story instead.

People
- Everybody the idea mentions who matters to the story is in the cast and appears, also when they have no name yet: give them one. If two people are in conflict, both talk.
- One to three people in a scene. Adults, unless the idea says otherwise. Ordinary faces, natural hair colours, everyday clothes.
- name, sex and every he, she, his or her agree with each other.
- Make them easy to tell apart: different hair, different plain-coloured clothes.
- build_and_face: a few words, such as "slim, freckles, tired eyes", always with glasses, beard or moustache if there are any, and nothing about hair.
- skin: the skin tone, ending in the word skin, such as "light skin", "olive skin" or "dark brown skin".
- clothes: exact garments and colours from top to bottom, always with the length of the sleeves and naming the trousers or skirt and its colour, such as "a cream blouse with long sleeves and blue jeans". No logos or writing.
- hair: length, colour and style, ending in the word hair, such as "short curly black hair" or "long straight brown hair".
- voice: age, pitch, accent and manner, such as "a low, dry American voice".
- delivery: how everybody talks in this piece, such as "in a relaxed, natural conversational tone". Never describe mouths.

Rooms
- room: what the place is, in a few words. whole_room: what you see in a wide view.
- posture: whether everybody in this scene sits or stands. It stays that way for the whole scene, so nobody sits down, gets up or walks.
- No mirrors, switched-on screens or big dark windows: people come out wrong in the reflections.
- surfaces: the wall colour, the floor, the ceiling and the main furniture material, such as "pale sage green painted walls, a warm oak plank floor,
  a white ceiling and oak counters". Every view of the room repeats it, so it reads as one place.
- wall_one: what is behind the first speaker. wall_two: what is behind the person they talk to. wall_three: what is behind
  the third person. All three must look different.
- light: ordinary, soft and motivated, such as "soft daylight from a window". Faces are always clearly lit.
- Use the same room for the whole piece unless the idea needs another.
- objects: the few things the idea or the lines talk about that are there from the start, each with its place, such as
  "a white cup of black coffee standing on the table in front of Ruth". At most three, plain, standing or lying still, and never held: hands hide them. Empty if nothing matters.

Beats
- No smoke, steam, fire, spills or falling things unless the idea asks for them by name: let people talk about them instead.
- One beat is one shot. line: at most 14 words. speaker and talking_to: exact names from the cast.
- how: how an actor says this line. Always start with the word speaks: "speaks quietly", "speaks softly, unsure", "speaks flatly",
  "speaks with quiet amusement". Real people underplay. Vary it from line to line, and never use shouting unless the story needs it.
- For a beat without speech, leave speaker and line empty and describe what happens in small_action.
- small_action: one small, natural thing the speaker does with hands or eyes, in the present tense, starting with their name, such as
  "Ruth stirs her tea and looks up." Nothing about cameras or mouths, and nothing that puts a hand or a cup in front of the face of someone who speaks.
  Say plainly where hands are: "both hands in his pockets", "holding a mug in both hands". Vague hands come out as stray limbs. Never use pens, coins, keys or fiddling: those came out as a third hand. Whatever is held stays still: paper, photos and screens that get
  tilted, turned or passed on change their contents. Never name another person in it.
- new_object: only in a beat where somebody puts down a thing that matters to the story: that thing and where it now lies, such as "an old
  photograph lying flat in the middle of the table". It stays there for the rest of the scene. Empty in every other beat.
- laugh: how the studio audience reacts in a sitcom. Set-up lines get none. At most half the lines get a laugh, and the last gets big.
- sound_after: a sound in the room that follows the line, or empty. Never laughter: that is what laugh is for.
- While two people talk they look at each other, so never write that a speaker looks at a window, a cup or anything else during a line."""


def words(text):
    return len(re.findall(r"[\w'’]+", text))


def seconds_for(line):
    return max(4, min(8, round(words(line) / WORDS_PER_SECOND + 1.8)))


def plan(seconds):
    return max(3, round(seconds / 5))


SEEN = obj(sex={"type": "string", "enum": ["woman", "man"]}, age={"type": "integer"}, build_and_face=TEXT, skin=TEXT, hair=TEXT, clothes=TEXT)


def describe(photo):
    """What the person in a photo looks like, so the script and every later picture agree with it."""
    return brain.ask("Describe the person in this photo for a film's costume sheet. build_and_face: a few plain words, always with "
                     "glasses, beard or moustache if there are any, and nothing about hair. skin: the skin tone, ending in the word skin. hair: length, colour and "
                     "style, ending in the word hair. clothes: the exact garments and colours you can see, top to bottom, with the length of the sleeves. Guess the age.",
                     SEEN, pictures=[Path(photo)], temperature=0)


def quoted(idea):
    """Lines the idea gives word for word, short enough to be one beat."""
    found = re.findall(r'["\u201c]([^"\u201c\u201d]{6,160})["\u201d]', idea)
    return [q.strip() for q in found if 2 <= words(q) <= 14]


# things that came out as extra fingers, a third hand or a moving mouth-shaped blur when filmed
PROPS = re.compile(r"\b(pens?|pencils?|coins?|keys?|fiddl\w+|fidget\w*|taps?|tapping|drum\w*|wring\w*)\b", re.I)


# drifts over people and stains their clothes in the pictures
SMOKE = re.compile(r"\b(smok\w*|steam\w*|flames?|fire|burning|spill\w*|splash\w*)\b", re.I)
HERS, HIS = re.compile(r"\b(she|her|hers|herself)\b", re.I), re.compile(r"\b(he|him|his|himself)\b", re.I)


# the thing has to follow the verb closely: "keeps her hands in her lap and looks at the photo" moves nothing
TURNED = re.compile(r"\b(tilts|turns|flips|slides|pushes|passes|hands|waves|unfolds|folds|swipes|scrolls|tilting|turning|sliding|passing|handing)\b"
                    r"(?:\s+(?!(?:and|in|on|at|to|toward|towards|from|away|while|resting|folded|near|beside|by|above|under|next|around)\b)[\w'\u2019-]+){0,4}?\s+"
                    r"(paper|page|sheet|photo\w*|picture|letter|note|map|book|menu|phone|screen|card|newspaper)s?\b", re.I)


def check_story(want, wanted=(), lines=(), idea=""):
    asked = [0]

    def plainer(b, problem):
        """Asks for another action. The last time it puts in a plain one itself: a small matter of style must not cost the whole film."""
        if asked[0] < 3:
            raise StudioError(problem)
        b["small_action"] = f"{b['speaker']} stays still, with both hands resting." if b["speaker"] else "Everyone stays still."

    def check(s):
        asked[0] += 1
        for sc in s["scenes"]:
            for key in ("whole_room", "wall_one", "wall_two", "wall_three"):
                bad = re.search(r"\b(mirrors?|televisions?|tv|monitors?|computer screens?)\b", sc[key], re.I)
                if bad and bad.group(0).lower() not in idea.lower():
                    raise StudioError(f"The room has a {bad.group(0)} in {key}. Reflections and screens film badly. Put something else there.")
        have = " | ".join(" ".join(re.findall(r"[a-z0-9']+", b["line"].lower().replace("\u2019", "'"))) for sc in s["scenes"] for b in sc["beats"])
        for q in lines:
            if " ".join(re.findall(r"[a-z0-9']+", q.lower().replace("\u2019", "'"))) not in have:
                raise StudioError(f"The idea gives the line \"{q}\" word for word. Put it in exactly, as one beat.")
        for n in wanted:
            if n.lower() not in [p["name"].strip().lower() for p in s["cast"]]:
                raise StudioError(f"{n} must be in the cast, under exactly that name.")
        for p in s["cast"]:
            p["name"] = p["name"].strip().title()
        names = [p["name"].strip() for p in s["cast"]]
        if len(set(names)) != len(names) or not all(names):
            raise StudioError("Every person needs their own name.")
        beats = [b for scene in s["scenes"] for b in scene["beats"]]
        for b in beats:
            for key in ("speaker", "talking_to"):
                b[key] = next((n for n in names if n.lower() == b[key].strip().lower()), "" if not b[key].strip() else b[key])
                if b[key] and b[key] not in names:
                    if key == "talking_to":
                        b[key] = ""
                    else:
                        raise StudioError(f"{b[key]} speaks but isn't in the cast. The cast is {', '.join(names)}.")
            if b["line"].strip() and not b["speaker"]:
                raise StudioError(f"Nobody is named as saying \"{b['line']}\".")
            if words(b["line"]) > LONGEST_LINE:
                raise StudioError(f"\"{b['line']}\" is too long. Use at most 14 words, or split it into two beats.")
        for b in beats:
            bad = PROPS.search(b["small_action"])
            if bad:
                plainer(b, f"The small_action \"{b['small_action']}\" uses \"{bad.group(0)}\", which films badly. Give that person something plainer to do.")
            bad = SMOKE.search(b["small_action"])
            if bad and bad.group(0).lower()[:4] not in idea.lower():
                plainer(b, f"The small_action \"{b['small_action']}\" shows \"{bad.group(0)}\", which films badly. Give that person something plainer to do.")
            sex = next((p["sex"] for p in s["cast"] if p["name"] == b["speaker"]), "")
            if (sex == "man" and HERS.search(b["small_action"]) and not HIS.search(b["small_action"])) or (sex == "woman" and HIS.search(b["small_action"]) and not HERS.search(b["small_action"])):
                raise StudioError(f"{b['speaker']} is a {sex} in the cast, but the small_action says \"{b['small_action']}\". Make name, sex and he or she agree.")
            if TURNED.search(b["small_action"]):
                plainer(b, f"In the small_action \"{b['small_action']}\" something with a picture or writing on it is moved, and its contents change when filmed. Have it held still, or lying on the table.")
        if len(names) > 1 and any(b["line"].strip() for b in beats) and len({b["speaker"] for b in beats if b["speaker"]}) < 2:
            raise StudioError("Only one person talks. Somebody else in the cast has to answer.")
        if not want - 1 <= len(beats) <= want + 2:
            raise StudioError(f"There are {len(beats)} beats. Write exactly {want}.")
        for scene in s["scenes"]:
            here = {b[k] for b in scene["beats"] for k in ("speaker", "talking_to") if b[k]}
            if len(here) > 3:
                raise StudioError("A scene has more than three people in it. Use at most three.")
        return s
    return check


def sentence(text):
    text = " ".join(text.split()).strip()
    return text and text[0].upper() + text[1:] + ("" if text[-1] in ".!?" else ".")


def person(p):
    noun = p["sex"]
    clothes = re.sub(r"^(wearing|a pair of)\s+", "", p["clothes"].strip().rstrip("."), flags=re.I)
    hair = re.sub(r"\bhair\b", "", p["hair"], flags=re.I).replace(",", " ")
    hair = re.sub(r"\b(in|with)?\s*(a|an)\s+", " with a ", hair, flags=re.I) if re.search(r"\b(braid|bun|ponytail|fringe)\b", hair, re.I) else hair
    head, _, tail = " ".join(hair.split()).strip(" .").partition(" with a ")
    hair = f"{head} hair" + (f" in a {tail}" if tail else "") if "bald" not in head.lower() else "a bald head"
    face = ", ".join(x.strip() for x in p["build_and_face"].strip().rstrip(".").split(",") if x.strip() and not re.search(r"\bhair\b", x, re.I))
    # Whoever is filmed from behind is drawn from these words alone, so skin tone and glasses have to be in them.
    skin = p.get("skin", "").strip().rstrip(".")
    skin = skin and (skin if "skin" in skin.lower() else f"{skin} skin")
    return {"name": p["name"].strip(), "voice": p["voice"].strip().rstrip("."),
            "look": f"an ordinary-looking {p['age']} year old {noun}, {', '.join(x for x in (face, skin, hair) if x)}, wearing clean, neat clothes: {clothes}",
            "short": f"the {noun} with {hair}"}


NOTHING = re.compile(r"\W*(none|nothing|empty|no objects?|n/?a)?\W*", re.I)


def spoken(how):
    """How a line is said, without where the eyes go: people who talk look at each other."""
    parts = [x.strip() for x in how.strip().rstrip(".").split('"')[0].split(",")]
    kept = [x for i, x in enumerate(parts) if i == 0 or not re.search(r"\b(look\w*|eyes?|gaz\w+|glanc\w+|star(es|ing)|hands?|lean\w*|turn\w*)\b", x, re.I)]
    return ", ".join(x for x in kept if x)


def coverage(story):
    """Decides the camera for every beat."""
    laughs = {"chuckle": "right after the line a live studio audience chuckles softly",
              "big": "right after the line a live studio audience bursts into warm laughter"} if story["laughs"] else {}
    cast, shots = [person(p) for p in story["cast"]], []
    # two people with the same short description would confuse the video model, so fall back to clothes
    seen = [p["short"] for p in cast]
    for p, raw in zip(cast, story["cast"]):
        if seen.count(p["short"]) > 1:
            p["short"] = f"the {raw['sex']} in {raw['clothes'].strip().rstrip('.')}"
    for n, sc in enumerate(story["scenes"], 1):
        light = f"Lighting: {sc['light'].strip().rstrip('.')}, soft and flattering, reaching every face from the camera's side, gentle shadows, clean healthy skin with natural texture."
        room = sc["room"].strip().rstrip(".")
        # Tested: without this each side of a room came out as another room; copying the first picture repeated the same wall.
        same = f"The whole room has {sc['surfaces'].strip().rstrip('.')}." if sc.get("surfaces", "").strip() else ""
        wide = f"Inside {room}, a real place in everyday use, clean and well kept, with fresh paint and a few personal things. {sentence(sc['whole_room'])} {same} {light}"
        walls = [f"Inside {room}, a real place in everyday use, clean and well kept, with fresh paint and a few personal things. Behind is {sc[w].strip().rstrip('.')}. {same} {light}" for w in ("wall_one", "wall_two", "wall_three")]
        # sides are fixed the first time two people talk, and kept: that is the 180 degree rule
        order = []
        for b in sc["beats"]:
            order += [x for x in (b["speaker"], b["talking_to"]) if x and x not in order]
        left, right = (order + [None, None])[:2]
        hush = sc["background_sound"].strip().rstrip(".")
        hush = "quiet room tone, a soft steady hum" if re.fullmatch(r"\W*(none|nothing|silence|silent|empty|no sound|quiet)?\W*", hush, re.I) else hush
        last = len(sc["beats"]) - 1
        things = [x for x in [sc.get("objects", "").strip().rstrip(".")] if x and not NOTHING.fullmatch(x)]
        for i, b in enumerate(sc["beats"]):
            who, line, action = b["speaker"], b["line"].strip().strip('"'), sentence(b["small_action"])
            # an action that names somebody else would put them in the wrong shot
            for p in cast:
                action = re.sub(rf"\b{re.escape(p['name'])}\b", p["name"], action, flags=re.I)
            others = [p["name"] for p in cast if p["name"] != who]
            if who and any(re.search(rf"\b{re.escape(o)}\b", action) for o in others):
                action = f"{who} pauses for a moment and looks down."
            sound = ", ".join(x for x in (laughs.get(b["laugh"], "") if line else "", "" if re.fullmatch(r"\W*(none|nothing|silence|empty|laugh\w*|no sound)\W*", b["sound_after"], re.I) else b["sound_after"].strip().rstrip(".")) if x) or hush
            shot = {"set": f"scene {n}", "sound": sound, "seconds": seconds_for(line), "behind": [], "gesture": action,
                    "lines": [{"who": who, "text": line, "how": spoken(b["how"])}] if line else []}
            new = b.get("new_object", "").strip().rstrip(".")
            new = "" if NOTHING.fullmatch(new) else new
            things += [new] if new else []
            shown = f" Clearly visible: {'; '.join(things)}." if things else ""  # a film about a cup of coffee once had no cup in it
            pose = sc.get("posture", "")
            both = {"sitting": " Both are sitting, across a table from each other.", "standing": " Both are standing."}.get(pose, "")
            alone = f" {who} is {pose}." if pose and who else ""
            facing = f"{left} is on the left in profile facing right, {right} is on the right in profile facing left, looking at each other.{both}" if right else ""
            if new and not line and right:  # in a silent beat about a thing, everybody once looked at each other and nobody at the thing
                facing = facing.replace("looking at each other.", f"both looking down at {new[0].lower() + new[1:]}.")
            pair = right and who in (left, right) and b["talking_to"] in ("", left, right)
            # two shots of both people in a row look like one shot with a jump in it, so the last line goes to the speaker's face
            again = i == last > 0 and pair and line and not new and shots[-1]["set"] == shot["set"] and shots[-1]["camera"].startswith("Medium two-shot")
            if (pair and i in (0, last) and not again) or (right and new):  # a close-up would leave a thing on the table out of the picture
                size = ("Wide shot of the room from the side, both people seen from the knees up, 35mm lens." if i == 0
                        else "Medium two-shot from the side, 50mm lens.")
                shot.update(place=wide, cast=[left, right], action=f"{facing} {action}{shown}", camera=size)
            elif pair:
                other = right if who == left else left
                way = "to the right" if who == left else "to the left"
                if again or i > (1 if last <= 3 else 2):  # first the room, then over a shoulder, then the faces
                    shot.update(place=walls[0 if who == left else 1], cast=[who], close="left" if who == left else "right",
                                action=f"{action}{alone} {who} looks {way}, past the camera, at someone out of view.",
                                camera="Close-up from the chest up, 85mm lens.")
                    shots.append(shot)
                    continue
                shot.update(place=walls[0 if who == left else 1], cast=[left, right], behind=[other],
                            action=f"{action}{alone} {who} looks {way}, at {other}, with the face turned partly towards the camera in three-quarter view, and stays facing that way. {other} stays still, turned away.{shown}",
                            camera="Over-the-shoulder shot, 65mm lens.")
            elif who:
                shot.update(place=walls[0 if who == left else 1 if who == right else 2], cast=[who], action=f"{action}{alone} {who} is seen in three-quarter view, looking off to the left.",
                            camera="Medium shot, 50mm lens.")
            else:
                named = [p["name"] for p in cast if re.search(rf"\b{re.escape(p['name'])}\b", action)][:2]
                shot.update(place=wide, cast=[x for x in (left, right) if x in named] or named, action=action + shown, camera="Medium shot from the side, 50mm lens.")
            shots.append(shot)
    finish = {"sitcom": "Real television comedy filmed on location", "drama": "Real television drama filmed on location",
              "thriller": "Real crime drama filmed on location, quiet and tense", "advert": "Real high-end commercial filmed on location",
              "documentary": "Real documentary footage"}.get(story["kind"], "Real film shot on location")
    return {"title": story["title"].strip()[:80], "cast": cast, "shots": shots, "delivery": story["delivery"].strip().rstrip("."), "seed": 7,
            "look": f"{finish}, natural colours, true skin tones, soft contrast, deep focus with the whole room sharp from front to back, clear detailed background, crisp clean picture, steady exposure."}


def write(idea, seconds=30, seed=1, people=()):
    """`people` are the ones the user supplied: [{"name", "about", "photo", "voice_sample"}], all but the name optional."""
    idea, people = idea.strip(), [p for p in people if p.get("name", "").strip()]
    if len(idea) < 8:
        raise StudioError("Describe your idea in a sentence or two.")
    seconds = max(10, min(MAX_SECONDS, int(seconds)))
    want = plan(seconds)
    brain.start()
    task = f"The idea:\n{idea}\n\nWrite exactly {want} beats in total, for about {seconds} seconds of film."
    try:
        given = []
        for p in people:
            seen = describe(p["photo"]) if p.get("photo") else None
            given.append(f"- {p['name'].strip()}: " + " ".join(filter(None, [
                p.get("about", "").strip(),
                seen and (f"From their photo, which the film will use: a {seen['sex']} of about {seen['age']}, {seen['build_and_face']}, {seen['skin']}, {seen['hair']}, "
                          f"wearing {seen['clothes']}. Copy these looks exactly."),
                p.get("voice_sample") and "Their real voice is on a recording, so only describe its tone."])))
        if given:
            task += ("\n\nThe user supplied these people. Every one of them must be in the cast under exactly this name, and what is said about them "
                     "is fixed. Add other people only if the idea needs them.\n" + "\n".join(given))
        model = brain.writer()
        check = check_story(want, [p["name"].strip() for p in people], quoted(idea), idea)
        story = brain.ask(task, STORY, system=SYSTEM, temperature=0.8, seed=seed, check=check, model=model)
        # a first draft is rarely the best one, and a second pass costs seconds
        story = brain.ask(f"{task}\n\nHere is the first draft:\n{json.dumps(story, ensure_ascii=False)}\n\nRewrite it as a strict script editor. Keep the people, "
                          "the rooms and any lines the idea asked for. Every line must answer the one before it and make sense to someone hearing it once. "
                          "Cut lines that only explain. Make each person want something. Pay off something planted early in the last line. "
                          f"Check that the story makes sense from start to end. Still exactly {want} beats.",
                          STORY, system=SYSTEM, temperature=0.6, seed=seed + 50, check=check, model=model)
    finally:
        brain.stop()
    script = coverage(story)
    for p in people:
        for mine in script["cast"]:
            if mine["name"].lower() == p["name"].strip().lower():
                mine.update({k: p[k] for k in ("photo", "voice_sample") if p.get(k)})
    script["idea"] = idea
    return script
