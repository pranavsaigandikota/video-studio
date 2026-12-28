"""Writes scripts/6-spin-cycle.json: "Spin Cycle", an original 30-second hangout sitcom with a studio audience."""
import json
from pathlib import Path

LIGHT = "Lighting: bright, warm, even TV studio light from the front, no dark shadows."
BENCH = f"On a long green bench in a cosy late-night laundrette, a row of round yellow washing machines and potted plants behind. {LIGHT}"
DRYER = f"Beside an open yellow tumble dryer in a cosy late-night laundrette, a folding table and potted plants behind. {LIGHT}"
LAUGH = "right after the line a live studio audience bursts into warm laughter"
CAST = [
    {"name": "Odalys", "look": "Odalys Vega, a Cuban woman of 28 with a short curly black bob, wearing blue denim dungarees over a striped "
     "red and white top", "short": "The woman with the curly black bob", "voice": "a warm, teasing voice with a light Cuban accent"},
    {"name": "Femi", "look": "Femi Bright, a tall Black man of 30 with a shaved head and big square clear glasses, wearing a teal cardigan "
     "over a white shirt", "short": "The tall man with big glasses", "voice": "a smooth, over-confident London voice"},
    {"name": "Nell", "look": "Nell Hargreave, a tall, broad-shouldered grown white woman of 38 with short natural brown hair, laughter lines and big gold hoop earrings, wearing a grey blazer over a black T-shirt",
     "short": "The tall woman with short brown hair", "voice": "a cheerful, slightly guilty voice with a Yorkshire accent"},
    {"name": "Jumper", "prop": True, "look": "one tiny shrunken purple knitted jumper, small enough for a doll"},
]


def shot(place, cast, action, camera, who, text, sound=LAUGH):
    return {"place": place, "cast": cast, "action": action, "camera": camera, "sound": sound, "seconds": 5, "lines": [{"who": who, "text": text}]}


SHOTS = [
    shot(BENCH, ["Odalys", "Femi"], "They sit close together like old friends. Femi leans back with crossed arms. Odalys folds a towel.",
         "Medium two-shot from the front, still camera.", "Femi", "I've decided to be mysterious.", "soft hum of washing machines"),
    shot(BENCH, ["Odalys"], "Odalys stops folding and looks to one side with a fond smirk.", "Close-up of her face and shoulders, still camera.",
         "Odalys", "You texted us that. Twice."),
    shot(BENCH, ["Femi"], "Femi nods proudly.", "Close-up of his face and shoulders, still camera.", "Femi", "The second one was a winking face."),
    shot(DRYER, ["Nell", "Jumper"], "Nell holds up the tiny purple jumper by its sleeves with a guilty smile.", "Medium shot from the front, still camera.",
         "Nell", "Quick question. Does anyone own a cat?"),
    shot(BENCH, ["Femi"], "Femi stares ahead in quiet horror.", "Close-up of his face and shoulders, still camera.",
         "Femi", "That's my interview jumper."),
    shot(BENCH, ["Odalys", "Femi", "Jumper"], "Femi, the man on the right, sadly holds the tiny purple jumper against his own chest with both hands. "
         "Odalys, the woman on the left, has empty hands in her lap and looks at him kindly.", "Medium two-shot from the front, still camera.", "Odalys", "Well. Now you're mysterious.",
         "right after the line a live studio audience roars with laughter and applauds"),
]
script = {"title": "Spin Cycle: mysterious", "seed": 7, "cast": CAST, "shots": SHOTS,
          "delivery": "in a relaxed, natural conversational tone with quick comic timing",
          "look": "Classic multi-camera studio sitcom on a real set, crisp and colourful, true skin tones, clean sharp picture, steady exposure."}
out = Path(__file__).resolve().parent / "scripts" / "6-spin-cycle.json"
out.write_text(json.dumps(script, indent=1), encoding="utf-8")
print(out.name, len(SHOTS), "shots", sum(s["seconds"] for s in SHOTS), "seconds")
