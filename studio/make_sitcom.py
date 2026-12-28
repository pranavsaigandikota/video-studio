"""Writes scripts/5-sitcom.json: "Unclaimed", an original 30-second sitcom scene with a studio audience."""
import json
from pathlib import Path

SET = ("Behind the wooden counter of a cosy lost property office, shelves full of umbrellas, suitcases and hats behind. Lighting: bright, "
       "warm, even TV studio light from the front, no dark shadows.")
DOOR = ("In front of the glass entrance door of a cosy lost property office, a coat stand and a noticeboard beside it. Lighting: bright, "
        "warm, even TV studio light from the front, no dark shadows.")
QUIET = "quiet room"
LAUGH = "right after the line a live studio audience bursts into warm laughter"
CAST = [
    {"name": "Winnie", "look": "Winnie Adeyemi, a short, sturdy Black woman of 63 with cropped white hair and round green glasses, wearing a "
     "mustard cardigan over a navy blouse", "short": "The older woman with green glasses", "voice": "a dry, unhurried, warm voice with a Nigerian accent"},
    {"name": "Gus", "look": "Gus Lindqvist, a round-faced white man of 29 with messy ginger hair and a short ginger beard, wearing a light "
     "blue shirt, a crooked bow tie and brown braces", "short": "The ginger man with the bow tie", "voice": "a bright, eager voice with a Swedish accent"},
    {"name": "Barnaby", "look": "Barnaby Poole, a very tall, thin white man of 70 with a long white moustache, wearing a bright yellow raincoat",
     "short": "The tall old man in the yellow raincoat", "voice": "a polite, embarrassed, posh English voice"},
    {"name": "Shoe", "prop": True, "look": "one single shiny red leather left shoe with a white lace"},
]


def shot(place, cast, action, camera, who=None, text=None, sound=LAUGH):
    return {"place": place, "cast": cast, "action": action, "camera": camera, "sound": sound, "seconds": 5,
            "lines": [{"who": who, "text": text}] if who else []}


SHOTS = [
    shot(SET, ["Winnie", "Gus", "Shoe"], "Gus proudly holds up one red shoe. Winnie writes in a notebook without looking up.",
         "Medium two-shot from the front, still camera.", "Gus", "Somebody lost a left shoe. Again.", QUIET),
    shot(SET, ["Winnie"], "Winnie looks up over her glasses, unimpressed.", "Medium close-up, still camera.",
         "Winnie", "That's eleven left shoes, Gus."),
    shot(SET, ["Gus"], "Gus has an idea and raises one finger, completely serious.", "Medium close-up, still camera.",
         "Gus", "So we're looking for a very unlucky centipede."),
    shot(SET, ["Winnie"], "Winnie slowly closes her notebook.", "Medium close-up, still camera.",
         "Winnie", "Or one man who never learns."),
    shot(DOOR, ["Barnaby"], "Barnaby stands inside the door, looks down at his feet and then up, embarrassed.", "Medium shot from the front, still camera.",
         "Barnaby", "Hello. It's happened again.", "a shop bell rings, then right after the line a live studio audience roars with laughter"),
    shot(SET, ["Winnie", "Gus", "Shoe"], "Gus holds the red shoe. They slowly turn their heads and look at each other.",
         "Medium two-shot from the front, still camera.", sound="a live studio audience laughs loudly and then applauds"),
]
script = {"title": "Unclaimed: eleven left shoes", "seed": 7, "cast": CAST, "shots": SHOTS,
          "delivery": "in a relaxed, natural conversational tone with dry comic timing",
          "look": "Classic studio sitcom filmed on a real set, crisp and colourful, true skin tones, clean sharp picture, steady exposure."}
out = Path(__file__).resolve().parent / "scripts" / "5-sitcom.json"
out.write_text(json.dumps(script, indent=1), encoding="utf-8")
print(out.name, len(SHOTS), "shots", sum(s["seconds"] for s in SHOTS), "seconds")
