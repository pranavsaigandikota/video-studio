"""The rules that turn a story into shots, and the ones that send a draft back to the writer."""
import copy
import unittest

from fakes import engine

import writer

PERSON = {"age": 30, "build_and_face": "slim, freckles", "skin": "light skin", "clothes": "a navy shirt with long sleeves and grey trousers", "voice": "a low voice"}
BEAT = {"how": "speaks quietly", "small_action": "", "new_object": "", "sound_after": "", "laugh": "none"}


def story(*beats, **scene):
    room = {"room": "a small kitchen", "posture": "sitting", "surfaces": "white walls", "whole_room": "a table", "wall_one": "a shelf", "wall_two": "a door",
            "wall_three": "a window", "light": "soft daylight", "background_sound": "a fridge hums", "objects": "", **scene}
    return {"title": "Tea", "kind": "drama", "laughs": False, "delivery": "calmly", "cast": [
        {"name": "Ann", "sex": "woman", "hair": "long brown hair", **PERSON}, {"name": "Ben", "sex": "man", "hair": "short black hair", **PERSON}],
        "scenes": [{**room, "beats": [{**BEAT, "speaker": a, "talking_to": b, "line": line, **more} for a, b, line, more in beats]}]}


GOOD = [("Ann", "Ben", "You kept the letter.", {}), ("Ben", "Ann", "I never opened it.", {}), ("Ann", "Ben", "Then open it now.", {}), ("Ben", "Ann", "No.", {})]


class Rules(unittest.TestCase):
    def refuse(self, words, s, want=4, **more):
        with self.assertRaisesRegex(engine.StudioError, words):
            writer.check_story(want, **more)(copy.deepcopy(s))

    def test_a_good_story_passes(self):
        writer.check_story(4)(story(*GOOD))

    def test_drafts_that_would_film_badly_go_back(self):
        self.refuse("mirror", story(*GOOD, wall_one="a big mirror"))
        self.refuse("too long", story(("Ann", "Ben", "word " * 20, {}), *GOOD[1:]))
        self.refuse("isn't in the cast", story(("Zoe", "Ben", "Hello.", {}), *GOOD[1:]))
        self.refuse("Write exactly 8", story(*GOOD), want=8)
        self.refuse("Only one person talks", story(*[("Ann", "Ben", "Hello.", {})] * 4))
        self.refuse("word for word", story(*GOOD), lines=["The bus has gone"])
        self.refuse("must be in the cast", story(*GOOD), wanted=["Cleo"])

    def test_a_small_matter_of_style_does_not_cost_the_film(self):
        check, s = writer.check_story(4), story(("Ann", "Ben", "You kept it.", {"small_action": "Ann taps her pen."}), *GOOD[1:])
        for _ in range(2):
            with self.assertRaises(engine.StudioError):
                check(copy.deepcopy(s))
        self.assertIn("stays still", check(copy.deepcopy(s))["scenes"][0]["beats"][0]["small_action"])

    def test_lines_in_quotes_are_kept(self):
        self.assertEqual(writer.quoted('She says "The bus has gone" and leaves.'), ["The bus has gone"])


class Camera(unittest.TestCase):
    def test_people_keep_their_side_of_the_room(self):
        shots = writer.coverage(story(*GOOD))["shots"]
        self.assertEqual(shots[0]["cast"], ["Ann", "Ben"])
        for shot in shots:
            if shot.get("close"):
                self.assertEqual(shot["close"], "left" if shot["cast"] == ["Ann"] else "right")

    def test_every_line_is_filmed_once_and_in_order(self):
        shots = writer.coverage(story(*GOOD))["shots"]
        self.assertEqual([line["text"] for s in shots for line in s["lines"]], [g[2] for g in GOOD])

    def test_shot_length_follows_the_line(self):
        self.assertEqual(writer.seconds_for("No."), 4)
        self.assertEqual(writer.seconds_for("word " * 40), 8)


if __name__ == "__main__":
    unittest.main()
