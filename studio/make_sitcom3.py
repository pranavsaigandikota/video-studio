"""Writes scripts/7-false-alarm.json: "False Alarm", an original 30-second sitcom about an earthquake lab under a bowling alley."""
import json
from pathlib import Path

LIGHT = "Lighting: soft, ordinary indoor light from ceiling lamps and one window, natural skin with visible texture, slightly uneven."
ROOM = "a lived-in basement earthquake lab, cluttered with mugs, cables and paper piles."
WIDE = f"Inside {ROOM} Two desks, a paper-drum seismograph and a big map on a cream wall. {LIGHT}"
CLAIRE_SIDE = f"The left side of {ROOM} Behind is a cream wall with metal shelves of rock samples and an old filing cabinet. {LIGHT}"
MARTIN_SIDE = f"The right side of {ROOM} Behind is a wooden door, a coat hook with a jacket and a crowded cork noticeboard. {LIGHT}"
RAY_SIDE = f"The back corner of {ROOM} Behind is a small high window, stacked boxes and a computer screen. {LIGHT}"
LAUGH = "right after the line a live studio audience bursts into warm laughter"
CAST = [
    {"name": "Claire", "look": "Claire Donnelly, a white woman of 32 with straight shoulder-length natural brown hair and natural make-up, wearing a "
     "plain cream blouse and blue jeans", "short": "The woman with long brown hair", "voice": "a clear, amused Irish voice"},
    {"name": "Martin", "look": "Martin Kessler, a white man of 34 with short neat brown hair and a trimmed brown beard, wearing a plain navy "
     "jumper over a white shirt collar", "short": "The bearded man in the navy jumper", "voice": "an earnest, slightly nervous American voice"},
    {"name": "Raymond", "look": "Raymond Osei, a Black man of 36 with short black hair and thin black glasses, wearing a plain grey polo shirt",
     "short": "The man in the grey polo shirt", "voice": "a calm, dry, deep American voice"},
    {"name": "Graph", "prop": True, "look": "one white sheet of paper with a single hand-drawn rising red line and no writing"},
]


HOW = {'The ground moved when you walked in.': 'speaks quietly, a little nervous', "That's the bowling alley upstairs.": 'speaks with quiet amusement', 'I made a graph of my feelings.': 'speaks softly, embarrassed', "I peer reviewed it. It's weak.": 'speaks dryly', "You didn't label your axis.": 'speaks quietly, a little puzzled', 'Dinner, Friday. Bring a better graph.': 'speaks warmly'}


def shot(place, cast, action, camera, who, text, sound=LAUGH, behind=()):
    return {"place": place, "set": "earthquake lab", "cast": cast, "behind": list(behind), "action": action,
            "camera": camera, "sound": sound, "seconds": 5, "lines": [{"who": who, "text": text, "how": HOW[text]}]}


# Claire is always on the left looking right, Martin always on the right looking left, so their eyes meet.
OVER = "Over-the-shoulder shot, 65mm lens."
SHOTS = [
    shot(WIDE, ["Claire", "Martin"], "Claire, in her cream blouse and long blue jeans, sits at a desk on the left, side on, holding a clipboard on her lap. Martin stands on the right, turned towards her, "
         "both hands in his trouser pockets.", "Wide shot of the room, 35mm lens.", "Martin", "The ground moved when you walked in.", "a low rumble from upstairs, room tone"),
    shot(CLAIRE_SIDE, ["Claire", "Martin"], "Claire stops writing, glances at the ceiling, blinks and looks up to the right with a small smile.", OVER,
         "Claire", "That's the bowling alley upstairs.", behind=["Martin"]),
    shot(MARTIN_SIDE, ["Claire", "Martin"], "Martin stands with both hands in his trouser pockets, shifts his weight and looks down to the left, serious.", OVER,
         "Martin", "I made a graph of my feelings.", behind=["Claire"]),
    shot(RAY_SIDE, ["Raymond"], "Raymond sits alone behind a desk, turned to the right, holding a mug of tea in both hands, and looks to the right over his glasses.", "Medium shot, 50mm lens.",
         "Raymond", "I peer reviewed it. It's weak."),
    shot(CLAIRE_SIDE, ["Claire", "Martin", "Graph"], "Claire holds the sheet of paper still in both hands without moving it, frowns at it, then looks up to the right.", OVER,
         "Claire", "You didn't label your axis.", behind=["Martin"]),
    shot(WIDE, ["Claire", "Martin"], "Claire stands on the left and Martin stands on the right, facing each other in profile. Claire holds the clipboard low in both hands and smiles warmly at him. Martin keeps both hands in his trouser pockets and stays still.",
         "Medium two-shot from the side, 50mm lens.", "Claire", "Dinner, Friday. Bring a better graph.",
         "right after the line a live studio audience laughs, cheers and applauds"),
]
script = {"title": "False Alarm: the graph", "seed": 7, "cast": CAST, "shots": SHOTS,
          "delivery": "in a relaxed, natural conversational tone with quick comic timing",
          "look": "Real television comedy filmed on location, natural muted colours, true skin tones, soft contrast, slight film grain, steady exposure."}
out = Path(__file__).resolve().parent / "scripts" / "7-false-alarm.json"
out.write_text(json.dumps(script, indent=1), encoding="utf-8")
print(out.name, len(SHOTS), "shots", sum(s["seconds"] for s in SHOTS), "seconds")
