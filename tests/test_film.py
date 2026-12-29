"""A whole film from script to finished file, with real ffmpeg and everything that needs a graphics card replaced.

The third shot's first take has a cut in it. The real check has to notice, order a retake, and keep the good one."""
import json
import os
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from fakes import Studio, ffmpeg

import brain
import checks
import engine
import scene

H3_READY = scene.h3_ready  # the tests replace it
SCRIPT = {"title": "Test", "seed": 7, "look": "Plain.", "cast": [{"name": "Ann", "look": "a woman", "short": "the woman with brown hair", "voice": "a calm voice"}],
          "shots": [{"cast": ["Ann"], "place": "a kitchen", "set": "one", "action": "Ann waits.", "camera": "Medium shot.", "seconds": 3, "sound": "a fridge hums",
                     "lines": [{"who": "Ann", "text": "You kept the letter."}]},
                    {"cast": ["Ann"], "place": "a kitchen", "set": "one", "action": "Ann looks up.", "camera": "Close-up.", "seconds": 3},
                    {"cast": ["Ann"], "place": "a garden", "set": "two", "action": "Ann walks.", "camera": "Wide shot.", "seconds": 3}]}



class Base(unittest.TestCase):
    def setUp(self):
        self.studio = s = Studio()
        self.addCleanup(s.close)
        real, self.recorded = subprocess.run, 0
        for module, name, value in (
                (scene, "missing", lambda: []), (scene, "h3_ready", lambda draft=False: not draft), (scene, "SOUNDS", s.root / "sounds"), (scene, "BOX", s.root / "box"),
                (brain, "missing", lambda: []), (brain, "stop", lambda: None),
                (checks, "hands", lambda pictures, *_: {name: [] for name in pictures} | {f"{name}_seen": [2] for name in pictures}),
                (checks, "look", lambda *_: []), (checks, "describe_person", lambda *_: {"skin": "light", "hair": "brown", "sleeves": "long"}),
                (checks, "lips", lambda *_: []), (checks, "voices", lambda clips: set()),
                (checks, "listen", lambda files: {str(f): {"text": "You kept the letter.", "start": 0.2, "end": 1.4, "words": []} for f in files})):
            s.set(module, name, value)

        def run(args, **options):
            if "actors.py" not in str(args[1:2]):
                return real(args, **options)
            self.recorded += 1
            for line in json.loads(Path(args[2]).read_text(encoding="utf-8"))["lines"]:
                ffmpeg("-f", "lavfi", "-i", "sine=f=220:r=48000:d=1.6", s.root / "output" / "studio" / "film" / "voices" / f"{line['id']}.wav")
            return types.SimpleNamespace(returncode=0, stdout="", stderr="")
        s.set(scene.subprocess, "run", run)

    def job(self):
        return scene.SceneJob("film", json.loads(json.dumps(SCRIPT)))

    def filmed(self):
        return [g for g in self.studio.engine.graphs if any(n["class_type"] == "MiniMaxH3ImageToVideo" for n in g.values())]


class Film(Base):
    def test_from_script_to_finished_film(self):
        job = self.job()
        self.studio.engine.bad_seeds.add(job._seed(2, True))
        said = []
        final = job.run(lambda done, total, note=None: said.append(note))
        streams = json.loads(engine.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", final]))["streams"]
        video, sound = (next(s for s in streams if s["codec_type"] == kind) for kind in ("video", "audio"))
        self.assertEqual((video["width"], video["height"]), (1920, 1080))
        # three shots of 3 s; the change of place overlaps by half a second, the cut by 4 frames
        self.assertAlmostEqual(float(video["duration"]), 9 - 4 / 24 - 12 / 24, delta=0.1)
        self.assertAlmostEqual(float(video["duration"]), float(sound["duration"]), delta=0.1)
        self.assertEqual(len(self.filmed()), 4, "one retake, for the shot with the cut")
        self.assertIn("Retaking shot 3: the picture jumps to another view", said)
        self.assertEqual(job.notes(), {"0": [], "1": [], "2": []})
        self.assertEqual([k for k in job.timings() if k.startswith("filming")], ["filming shot 1", "filming shot 2", "filming shot 3"])

        # everything is on disk now, so continuing films nothing again
        before = len(self.studio.engine.graphs)
        self.job().run()
        self.assertEqual((len(self.studio.engine.graphs), self.recorded), (before, 1))

        # and a redo touches only its own shot
        kept = (job.work / "shot_000.mp4").stat().st_mtime_ns
        self.job().redo(1)
        self.assertFalse((job.work / "shot_001.mp4").exists())
        self.assertEqual((job.work / "shot_000.mp4").stat().st_mtime_ns, kept)


class Continue(Base):
    def test_stopping_and_continuing_keeps_the_finished_shots(self):
        with self.assertRaises(engine.Cancelled):
            self.job().run(cancelled=lambda: len(self.filmed()) >= 2)
        self.assertTrue((self.job().work / "shot_000.mp4").exists())
        self.assertFalse((self.job().work / "final.mp4").exists())
        already = len(self.filmed())
        self.job().run()
        self.assertLessEqual(len(self.filmed()) - already, 2)
        self.assertTrue((self.job().work / "final.mp4").exists())


    def test_the_best_take_survives_a_stop_during_a_retake(self):
        self.studio.engine.bad_seeds.add(self.job()._seed(2, True))
        with self.assertRaises(engine.Cancelled):
            self.job().run(cancelled=lambda: len(self.filmed()) >= 4)
        work = self.job().work
        self.assertEqual(((work / "shot_002.mp4").exists(), (work / "shot_002.best.mp4").exists()), (False, True))
        with mock.patch.object(scene, "RETAKES", 0):
            self.job().run()
        self.assertEqual(len(self.filmed()), 4, "the earlier take was used, nothing was filmed again")

    def test_a_draft_is_filmed_small_and_quickly_even_with_h3_installed(self):
        job = scene.SceneJob("film", json.loads(json.dumps(SCRIPT)) | {"draft": True})
        self.studio.engine.bad_seeds.add(job._seed(2, True))
        final = job.run()
        video = next(s for s in json.loads(engine.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", final]))["streams"] if s["codec_type"] == "video")
        self.assertEqual((video["width"], video["height"]), (1280, 720))
        self.assertEqual(self.filmed(), [], "H3 was not used")
        shots = [g for g in self.studio.engine.graphs if "v0" in g and "/raw_" in g.get("save", {}).get("inputs", {}).get("filename_prefix", "")]
        self.assertEqual(len(shots), 3, "one take a shot: a draft shows what is wrong and films nothing twice")
        self.assertIn("the picture jumps to another view", json.loads((job.work / "notes.json").read_text())["2"])
        for g in shots:
            self.assertEqual((g["v0"]["inputs"]["width"], g["v0"]["inputs"]["height"]), (640, 352))
            self.assertNotIn("full", g, "the slow model stays out of a draft")
        self.assertFalse(H3_READY(True))

    def test_a_redo_does_not_bring_the_old_take_back(self):
        work = self.job().work
        work.mkdir(parents=True)
        (work / "shot_001.best.mp4").write_bytes(b"old")
        self.job().redo(1)
        self.assertFalse((work / "shot_001.best.mp4").exists())


class Broken(Base):
    def broken(self, *_):
        raise engine.StudioError("It isn't answering.")

    def test_a_film_is_finished_when_a_check_cannot_run(self):
        for name in ("hands", "look", "lips"):
            self.studio.set(checks, name, self.broken)
        with self.assertLogs("studio.scene", "ERROR") as said:
            job = self.job()
            self.assertTrue(job.run().exists())
        self.assertEqual({k: v for k, v in job.notes().items()}, {str(k): ["not everything could be checked"] for k in range(3)})
        self.assertEqual({line.split("Couldn't ")[1].split(":")[0] for line in said.output}, {"count hands", "look at the pictures", "read lips"})

    def test_stop_still_works_inside_a_check(self):
        def stopped(*_):
            raise engine.Cancelled
        with mock.patch.object(checks, "look", stopped), self.assertRaises(engine.Cancelled):
            self.job().run()


class Unchecked(Base):
    def test_without_ollama_the_film_says_that_nothing_was_checked(self):
        with mock.patch.object(brain, "missing", lambda: ["qwen"]):
            job = self.job()
            job.run()
        self.assertEqual(job.notes()["0"], ["not checked, because Ollama wasn't running"])


class Shots(unittest.TestCase):
    def test_lines_that_do_not_fit_are_refused_instead_of_cut_off(self):
        lines = [{"who": "Ann", "text": "One."}] * 4
        job = scene.SceneJob("film", {"cast": [{"name": "Ann"}], "shots": [{"cast": ["Ann"], "lines": lines}]})
        with mock.patch.object(job, "_spoken", lambda: {f"0-{i}": {"seconds": 4.5} for i in range(4)}), self.assertRaisesRegex(engine.StudioError, "shot 1 take 18 seconds"):
            job._fit()

    def setUp(self):
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.studio.set(scene, "h3_ready", lambda draft=False: not draft)

    def test_h3_only_gets_lengths_it_can_film(self):
        for seconds in range(1, 13):
            frames = scene.filmed(seconds)
            self.assertEqual(frames % 17, 5)
            self.assertGreaterEqual(frames, max(124, seconds * scene.FPS + 1))

    def test_a_retake_gets_a_new_seed_and_the_others_keep_theirs(self):
        job = scene.SceneJob("film", json.loads(json.dumps(SCRIPT)))
        job.work.mkdir(parents=True)
        before = [job._seed(k, True) for k in range(3)]
        job._next_take("clip 1")
        after = [job._seed(k, True) for k in range(3)]
        self.assertEqual([a == b for a, b in zip(before, after)], [True, False, True])
        self.assertEqual(job._seed(1), scene.SceneJob("film", json.loads(json.dumps(SCRIPT)))._seed(1), "the opening picture stays")

    def test_what_a_check_asked_for_is_remembered_after_a_restart(self):
        job = scene.SceneJob("film", json.loads(json.dumps(SCRIPT)))
        job.work.mkdir(parents=True)
        job._mark("hush", 1)
        self.assertTrue(scene.SceneJob("film", json.loads(json.dumps(SCRIPT)))._marked("hush", 1))

    def test_steps_are_predicted_only_where_the_engine_can(self):
        for asked, can, wanted in (({}, True, True), ({"every_step": True}, True, False), ({}, False, False)):
            self.studio.set(scene, "offers", lambda kind, can=can: can)
            job = scene.SceneJob("film", {**json.loads(json.dumps(SCRIPT)), **asked})
            job.work.mkdir(parents=True, exist_ok=True)
            job._clip(1, "still.png", lambda: False)
            self.assertEqual("cache" in self.studio.engine.graphs[-1], wanted)
            (job.work / "shot_001.mp4").unlink()

    def test_a_film_that_will_be_shown_can_be_made_with_the_other_model(self):
        with tempfile.TemporaryDirectory() as models:
            for f in scene.H3:
                (Path(models) / f).parent.mkdir(parents=True, exist_ok=True)
                (Path(models) / f).touch()
            with mock.patch.object(scene, "MODELS", Path(models)):
                for new, old, wanted in (("", "", True), ("LTX", "", False), ("", "ltx", False), ("h3", "ltx", True)):  # the old name still counts
                    with mock.patch.dict(os.environ, {"FILMASTIC_FILM_WITH": new, "VIDEO_STUDIO_FILM_WITH": old}):
                        self.assertEqual(H3_READY(), wanted)

    def test_the_other_model_is_not_told_about_things_it_would_film(self):
        self.studio.set(scene, "h3_ready", lambda draft=False: False)
        script = json.loads(json.dumps(SCRIPT))
        script["shots"][0]["action"] = "Ann maintains steady eye contact. Ann looks to the right, past the camera, at someone out of view."
        said = scene.SceneJob("film", script).film_prompt(0)
        self.assertNotRegex(said, r"tripod|out of view|eye contact|\.[A-Z]")
        for kept in ("looks to the right, past the camera", "You kept the letter.", "The woman with brown hair is alone in the picture"):
            self.assertIn(kept, said)

    def test_what_somebody_says_is_never_changed(self):
        self.studio.set(scene, "h3_ready", lambda draft=False: False)
        script = json.loads(json.dumps(SCRIPT))
        script["shots"][0]["lines"][0]["text"] = "Look. You avoid eye contact."
        self.assertIn('"Look. You avoid eye contact."', scene.SceneJob("film", script).film_prompt(0))

    def test_a_stranger_is_worse_than_small_blemishes(self):
        job, scores = scene.SceneJob("film", json.loads(json.dumps(SCRIPT))), []
        for name in ("frame", "lips", "voices", "jumps"):
            self.studio.set(checks, name, lambda *_a: [])
        for seen in (["2 people instead of 1"], ["the speaker's lips hardly move"], ["a covered mouth", "a third hand"]):
            job.work.mkdir(parents=True, exist_ok=True)
            job._looks = lambda *_a, seen=seen: {0: seen}
            scores.append(job._judge([0], lambda: False)[0][1])
        self.assertGreater(scores[0], max(scores[1:]))

    def test_someone_who_is_not_in_the_cast_is_refused(self):
        with self.assertRaisesRegex(engine.StudioError, "Zoe"):
            scene.SceneJob("film", {"cast": [], "shots": [{"cast": ["Zoe"]}]})

    def test_the_graph_only_points_at_nodes_that_exist(self):
        g = scene.h3_graph("a.png", "x", 4, 1, "p", "line.wav")
        for name, n in g.items():
            for value in n["inputs"].values():
                if isinstance(value, list) and len(value) == 2 and isinstance(value[1], int):
                    self.assertIn(value[0], g, name)


if __name__ == "__main__":
    unittest.main()
