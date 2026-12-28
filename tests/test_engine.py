"""Talking to ComfyUI: a film takes an hour, so one late answer must not cost it, and a lost render must not hang it."""
import json
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from fakes import Studio

import engine

GRAPH = {"save": engine.node("SaveImage", images=["x", 0], filename_prefix="studio/t/f")}


class Render(unittest.TestCase):
    def setUp(self):
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.fake = self.studio.engine

    def test_returns_the_saved_pictures(self):
        files = engine.render(GRAPH)
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].exists())

    def test_survives_answers_that_break_off(self):
        self.fake.broken_answers = self.fake.half_answers = 3
        self.assertEqual(len(engine.render(GRAPH)), 1)
        self.assertEqual((self.fake.broken_answers, self.fake.half_answers), (0, 0))

    def test_gives_up_when_the_engine_stays_away(self):
        self.studio.set(engine, "PATIENCE", 0.1)
        self.fake.broken_answers = 10 ** 6
        with self.assertRaises(engine.Unreachable):
            engine.render(GRAPH)

    def test_notices_a_render_lost_in_a_restart(self):
        self.fake.forgets = True
        began = time.monotonic()
        with self.assertRaisesRegex(engine.StudioError, "restarted"):
            engine.render(GRAPH)
        self.assertLess(time.monotonic() - began, 60)  # waiting for it would take minutes

    def test_cancelling_stops_the_engine_too(self):
        self.fake.stuck = True
        stop = threading.Event()
        threading.Timer(0.1, stop.set).start()
        with self.assertRaises(engine.Cancelled):
            engine.render(GRAPH, stop.is_set)
        self.assertEqual(len(self.fake.interrupted), 1)

    def test_passes_on_the_engines_own_error(self):
        self.fake.error = "out of memory"
        with self.assertRaisesRegex(engine.StudioError, "KSampler: out of memory"):
            engine.render(GRAPH)


class WriteJson(unittest.TestCase):
    def setUp(self):
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.file = self.studio.root / "x.json"

    def test_tries_again_while_windows_locks_the_file(self):
        real, calls = Path.replace, []

        def locked(part, target):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError("in use")
            return real(part, target)
        with mock.patch.object(Path, "replace", locked), mock.patch("time.sleep"):
            engine.write_json(self.file, {"a": 1})
        self.assertEqual(json.loads(self.file.read_text()), {"a": 1})

    def test_a_failed_write_leaves_the_old_file_whole(self):
        engine.write_json(self.file, {"a": 1})
        with self.assertRaises(TypeError):
            engine.write_json(self.file, {"a": object()})
        self.assertEqual(json.loads(self.file.read_text()), {"a": 1})


if __name__ == "__main__":
    unittest.main()
