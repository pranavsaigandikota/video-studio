"""Writes the three "The Floor Between" scripts: a test scene, a 10-second talk, and a 2-minute episode.

Original story and characters. Edit the text here, or in the app, and render again.
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "scripts"
LOOK = ("Naturalistic big-city crime drama at night, filmed like a real TV show. Soft motivated light, true skin tones, natural "
        "contrast, muted colours, steady exposure that never flickers or changes, shallow depth of field, fine film grain.")

MARGO = {
    "name": "Margo",
    "look": "Margo Szabo, a tall white woman of 52 with a long black braid streaked with silver over one shoulder, heavy "
            "freckles, a strong hooked nose, wearing a burgundy leather coat over a charcoal roll-neck",
    "short": "The tall woman with the long braid",
    "voice": "a deep, flat, deadpan voice with a faint Hungarian accent",
}
DEV = {
    "name": "Dev",
    "look": "Dev Rautela, a lanky Indian man of 31 with a mop of loose black curls, a thin moustache and big ears, wearing a "
            "bright orange work jacket over a faded green hoodie",
    "short": "The lanky man in the orange jacket",
    "voice": "a quick, light, nervous voice with a Glasgow accent",
}
CASE = {
    "name": "Case",
    "prop": True,
    "look": "a small hard-shell travel case in chipped sky blue enamel with rounded corners and one white rubber handle",
}

# Each location carries its own fixed lighting, worded the same way in every shot.
LIFT = ("Inside an old freight elevator with matte grey brushed steel walls and a handrail. Lighting: one large soft white light above "
        "and beside the camera, out of frame, so faces are bright and clear with a gentle shadow on one cheek. No lamp in the picture.")
HALL = ("In a bare concrete corridor with no doors, an open freight elevator behind. Lighting: one large soft white light above "
        "and beside the camera, out of frame, so faces are bright and clear with a gentle shadow on one cheek. The far end is dimmer.")
STREET = ("On a damp city street at night outside a tall dark office tower. Lighting: soft neutral-white shop-window light on the "
          "faces from the left, small warm streetlights far away and out of focus.")
M, D, C = "Margo", "Dev", "Case"


def shot(place, cast, action, camera, who=None, text=None, sound="low electrical hum", seconds=5):
    return {"place": place, "cast": cast, "action": action, "camera": camera, "sound": sound, "seconds": seconds,
            "lines": [{"who": who, "text": text}] if who else []}


TEST = [
    shot(LIFT, [D], "Dev stares at the row of floor buttons, then looks round with a worried half smile.",
         "Medium close-up at eye level, steady camera.", D, "We're between nine and ten. There is no between."),
    shot(LIFT, [M], "Margo looks straight ahead, relaxed and quietly amused.",
         "Close-up, very slow push in, steady camera height.", M, "And yet the doors are opening."),
]

TALK = [{
    "place": LIFT, "cast": [M, D], "seconds": 10, "sound": "low electrical hum, a slow metal creak",
    "action": "They stand side by side facing the camera. Dev fidgets with his jacket zip. Margo stays completely still.",
    "camera": "Medium two-shot at eye level, very slow push in, one continuous take.",
    "lines": [{"who": D, "text": "I talk when I'm nervous. You may have noticed."},
              {"who": M, "text": "I assumed you were always in danger."}],
}]

# Director's plan: one visible light source per place, wide lens close to faces, still camera unless the story moves it,
# narration only over shots without a visible mouth, and an ending image that changes what came before.
STORE = ("Inside a long police evidence store, tall steel shelves of plain brown boxes on both sides. Lighting: one warm desk lamp "
         "low on the left side is the only light on people, everything beyond it falls into soft blue-grey shade.")


def narrate(place, cast, action, camera, text, sound, seconds=5):
    s = shot(place, cast, action, camera, "Margo", text, sound, seconds)
    s["lines"][0]["offscreen"] = True
    return s


SIGNATURE = [
    narrate(STORE, [M], "Margo walks slowly away from the camera down the aisle, seen from behind, small between the shelves.",
            "Wide shot from floor height, 24mm lens, still camera, she is right of centre.",
            "Every lie in this city has a shelf number.", "slow footsteps on concrete, low air vent"),
    narrate(STORE, [M], "Only Margo's hand and leather sleeve are visible. Her fingers stop at an empty gap between two boxes.",
            "Extreme close-up of the hand, 100mm lens, very shallow focus, no face in the picture.",
            "Except mine.", "fingertips on cardboard, low air vent", 4),
    shot(STORE, [M], "Margo looks at something below the frame and slowly stops breathing. She doesn't speak.",
         "Close-up, 40mm lens near her face, slightly below eye level, very slow push in.", sound="low air vent, a slow clock tick", seconds=4),
    shot(STORE, [D], "Dev stands still in the aisle with one hand on a shelf, looking past the camera.",
         "Medium shot, 50mm lens, still camera, he is left of centre with empty shelves beside him.",
         D, "You're here late.", "low air vent, a slow clock tick", 4),
    shot(STORE, [M], "Margo looks past the camera, perfectly calm.",
         "Close-up, 40mm lens near her face, still camera.", M, "So is the paperwork.", "low air vent, a slow clock tick", 4),
    shot(STORE, [M, C], "Seen from behind, Margo stands still and hides the small sky blue case behind her back with both hands.",
         "Medium shot of her back, 50mm lens, very slow push in towards the case, no face in the picture.",
         sound="a slow clock tick that stops", seconds=5),
]

EPISODE = [
    shot(STREET, [M], "Margo walks towards the tower entrance with her hands in her coat pockets.", "Wide shot, slow push in.",
         sound="distant traffic, footsteps on wet pavement"),
    shot(STREET, [D], "Dev jogs up holding a paper coffee cup, out of breath.", "Medium shot, slight handheld drift.",
         D, "You're the evidence lady? You're very tall.", "distant traffic"),
    shot(STREET, [M], "Margo looks past the camera, unimpressed, one eyebrow raised.", "Medium close-up of one person, steady.",
         M, "You're the elevator man. You're very orange.", "distant traffic"),
    shot(LIFT, [D], "Dev taps a floor button that doesn't light up.", "Medium close-up, steady.",
         D, "Every night at two, it stops where there's no floor."),
    shot(LIFT, [M], "Margo watches the numbers above the door.", "Close-up, slow push in.",
         M, "And who pays for the electricity on no floor?"),
    shot(LIFT, [M, D], "The elevator jolts to a stop. Dev grabs the rail and Margo doesn't move.", "Medium two-shot, camera shakes once.",
         sound="loud metal clunk, hum dies away"),
    shot(LIFT, [D], "Dev swallows and points at the doors.", "Close-up, steady.", D, "For the record, I wanted to be a dentist."),
    shot(HALL, [M, D], "They step out of the elevator into the corridor and look around.", "Wide shot from the far end of the corridor.",
         sound="slow footsteps, dripping water"),
    shot(HALL, [M, C], "Margo crouches beside the sky blue case standing alone on the floor.", "Medium shot, low angle.",
         M, "I logged this case. Eleven years ago.", "dripping water"),
    shot(HALL, [D], "Dev leans in and frowns.", "Medium close-up, steady.", D, "Then why isn't it in your store?", "dripping water"),
    shot(HALL, [M], "Margo's jaw tightens and she keeps her eyes down.", "Close-up, slow push in.",
         M, "Because somebody signed it out. With my name.", "dripping water"),
    shot(HALL, [D], "Dev slowly straightens up and glances back at the elevator.", "Medium close-up, slight handheld drift.",
         D, "Is this the part where I should be worried about you?", "dripping water"),
    shot(HALL, [M], "Margo looks up at him, perfectly calm.", "Close-up, steady.",
         M, "If I were guilty, the paperwork would be better.", "dripping water"),
    shot(HALL, [M, C], "Margo kneels facing the camera with the open sky blue case in front of her and looks down into it. "
         "Soft white light from inside the case falls on her face.", "Medium close-up of one person, low angle.",
         sound="two latches click"),
    shot(HALL, [D], "Dev looks down at something below the frame and his face falls.", "Close-up of one person facing the camera, steady.", D, "Keys. Hundreds of keys.", "soft metal rattle"),
    shot(HALL, [M], "Margo holds up one small brass key and reads its tag.", "Medium close-up, shallow focus.",
         M, "Every flat in this city that burned down that year.", "soft metal rattle"),
    shot(HALL, [M, D], "The elevator behind them starts to hum. They both turn their heads towards it.", "Medium two-shot, steady.",
         D, "Please tell me you pressed something.", "elevator motor starting"),
    shot(HALL, [M, C], "Margo stands holding the closed sky blue case by its handle, calm and cold.", "Low angle medium shot.",
         M, "No. Somebody wants their keys back.", "elevator motor rising"),
    shot(HALL, [D], "Dev pulls a small screwdriver from his pocket and grins nervously.", "Close-up, slight push in.",
         D, "Good thing I know how to stop an elevator.", "elevator motor rising"),
    shot(STREET, [M, D, C], "They walk towards the camera side by side, faces visible. Margo carries the closed sky blue case by its handle.",
         "Medium two-shot, camera tracking backwards.",
         D, "So. Same time tomorrow?", "light rain, distant siren"),
    shot(STREET, [M], "Margo keeps walking, with the smallest hint of a smile.", "Close-up, camera tracking backwards.",
         M, "Wear something quieter.", "light rain, distant siren"),
    shot("A tall dark office tower at night seen from the wet street.", [], "One window between two dark floors lights up. Nobody is in the frame.",
         "Slow tilt up the building.", sound="light rain, one low electrical hum", seconds=8),
]


def main():
    OUT.mkdir(exist_ok=True)
    for name, title, shots in (("1-test", "The Floor Between: test scene", TEST),
                               ("2-talk", "The Floor Between: ten seconds", TALK),
                               ("3-episode", "The Floor Between", EPISODE),
                               ("4-signature", "The Floor Between: the signature", SIGNATURE)):
        used = {n for s in shots for n in s["cast"]}
        cast = [p for p in (MARGO, DEV, CASE) if p["name"] in used]
        script = {"title": title, "seed": 7, "look": LOOK, "cast": cast, "shots": shots}
        (OUT / f"{name}.json").write_text(json.dumps(script, indent=1), encoding="utf-8")
        print(f"{name}: {len(shots)} shots, {sum(s['seconds'] for s in shots)} seconds, cast {[p['name'] for p in cast]}")


if __name__ == "__main__":
    main()
