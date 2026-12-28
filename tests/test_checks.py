"""The automatic checks. Clips are made with ffmpeg; answers of language models are given."""
import subprocess
import types
import unittest
from unittest import mock

from fakes import Studio, ffmpeg

import checks
import engine


class Words(unittest.TestCase):
    def test_numbers_are_read_like_they_are_spoken(self):
        self.assertEqual(checks.words_match("Ten minutes, twenty-one seconds.", "10 minutes 21 seconds"), 1.0)

    def test_a_wrong_word_is_noticed(self):
        self.assertLess(checks.words_match("The train is late.", "The train is great."), 0.95)

    def test_years_and_times_are_left_alone(self):
        self.assertEqual(checks.plain("at 10:30 in 1999"), ["at", "1030", "in", "1999"])

    def heard(self, text, gap_at=None):
        at, words = 0.0, []
        for i, w in enumerate(text.split()):
            at += 0.6 if i == gap_at else 0.05
            words.append((w, at, at + 0.2))
            at += 0.2
        return words

    def test_stray_words_after_a_pause_can_be_cut_off(self):
        found = checks.only("sit with me", self.heard("um sit with me", gap_at=1))
        self.assertAlmostEqual(found[2], 0.6)

    def test_stray_words_without_a_pause_cannot(self):
        self.assertIsNone(checks.only("sit with me", self.heard("um sit with me")))

    def test_wrong_words_cannot_be_rescued(self):
        self.assertIsNone(checks.only("sit with me", self.heard("um sit with him", gap_at=1)))


class People(unittest.TestCase):
    meant = {"skin": "light", "hair": "black", "sleeves": "long"}

    def test_the_right_person_passes(self):
        self.assertEqual(checks.same_person(dict(self.meant), self.meant), [])

    def test_small_differences_are_put_down_to_light(self):
        self.assertEqual(checks.same_person({"skin": "olive", "hair": "brown", "sleeves": "not visible"}, self.meant), [])

    def test_clear_differences_are_reported(self):
        self.assertEqual(len(checks.same_person({"skin": "dark brown", "hair": "blond", "sleeves": "short"}, self.meant)), 3)


class Pictures(unittest.TestCase):
    def ask(self, **seen):
        answer = {"count": 2, "people": [], "same_person_twice": False, "looking_into_lens": False, "mouth_covered": False, **seen}
        with mock.patch.object(checks.brain, "ask", return_value=answer):
            return checks.look("x.png", 2, False, True)

    def test_a_good_picture_passes(self):
        self.assertEqual(self.ask(), [])

    def test_problems_are_named(self):
        self.assertEqual(self.ask(count=3), ["3 people instead of 2"])
        self.assertEqual(self.ask(same_person_twice=True, looking_into_lens=True, mouth_covered=True),
                         ["the same person twice", "someone looks into the camera", "a covered mouth"])


class Clips(unittest.TestCase):
    def setUp(self):
        self.studio = Studio()
        self.addCleanup(self.studio.close)

    def test_a_cut_inside_a_shot_is_found(self):
        clip = self.studio.root / "cut.mp4"
        ffmpeg("-filter_complex", "color=black:s=320x180:r=24:d=1[a];color=white:s=320x180:r=24:d=1[b];[a][b]concat=n=2:v=1", clip)
        self.assertEqual(len(checks.jumps(clip)), 1)

    def test_a_steady_shot_passes(self):
        clip = self.studio.root / "steady.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=320x180:r=24:d=2", clip)
        self.assertEqual(checks.jumps(clip), [])

    def lips(self, speaking, resting, x=0.5):
        face = f'{{"x": 0.5, "size": 0.3, "sure": 0.95, "speaking": {speaking}, "resting": {resting}}}'
        with mock.patch.object(checks, "EYES", self.studio.root), mock.patch.object(checks, "frame"), mock.patch.object(checks, "seconds_of", return_value=4), \
                mock.patch.object(subprocess, "run", return_value=types.SimpleNamespace(returncode=0, stdout=face, stderr="")), \
                mock.patch.object(checks.brain, "ask", return_value={"x": x * 1000, "y": 500}):
            return checks.lips("x.mp4", "the woman", self.studio.root / "lips")

    def test_shut_lips_are_found(self):
        self.assertEqual(self.lips(5, 6), ["the speaker's lips hardly move"])

    def test_moving_lips_pass(self):
        self.assertEqual(self.lips(12, 6), [])

    def test_another_persons_face_is_not_judged(self):
        self.assertEqual(self.lips(5, 6, x=0.9), [])

    def test_talking_in_a_silent_shot(self):
        heard = {"a": {"text": "hello there", "pitch": 180, "stands_out": 20}, "b": {"text": "you", "pitch": None, "stands_out": 1}, "c": {"text": "", "pitch": None}}
        with mock.patch.object(checks, "listen", return_value=heard):
            self.assertEqual(checks.voices(["a", "b", "c"]), {"a"})

    def test_a_crash_without_a_message_is_still_reported(self):
        with mock.patch.object(checks, "EARS", self.studio.root), mock.patch.object(subprocess, "run", return_value=types.SimpleNamespace(returncode=1, stdout="", stderr="")):
            with self.assertRaisesRegex(engine.StudioError, "no message"):
                checks.listen(["a.wav"])

    def test_a_check_that_cannot_run_does_not_cost_the_film(self):
        broken = types.SimpleNamespace(returncode=1, stdout="", stderr="ImportError: cv2")
        with mock.patch.object(checks, "EARS", self.studio.root), mock.patch.object(checks, "EYES", self.studio.root), mock.patch.object(subprocess, "run", return_value=broken):
            with self.assertLogs("studio.checks", "ERROR") as said:
                self.assertEqual(checks.voices(["a.mp4"]), set())
                self.assertEqual(checks.lips("a.mp4", "the woman", self.studio.root / "lips"), [])
        self.assertEqual(len(said.output), 2)


if __name__ == "__main__":
    unittest.main()
