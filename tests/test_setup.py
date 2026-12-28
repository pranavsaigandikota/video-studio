"""The setup check has to give a clear list on a computer where nothing is installed yet, and never crash."""
import contextlib
import io
import unittest
from pathlib import Path
from unittest import mock

from fakes import Studio

import brain
import check_setup
import checks
import engine
import scene


class Setup(unittest.TestCase):
    def setUp(self):
        self.studio = s = Studio()
        self.addCleanup(s.close)
        for module, name, value in ((engine, "ROOT", s.root), (engine, "MODELS", s.root / "models"), (scene, "MODELS", s.root / "models"), (scene, "BOX", s.root / "box"),
                                    (checks, "EARS", s.root / "ears"), (checks, "EYES", s.root / "eyes" / "Scripts" / "python.exe"), (brain, "OLLAMA", "http://127.0.0.1:9")):
            s.set(module, name, value)

    def say(self):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = check_setup.main()
        return code, said.getvalue()

    def test_an_empty_computer_gets_a_list_instead_of_a_crash(self):
        self.studio.engine.close()
        with mock.patch.object(check_setup.shutil, "which", return_value=None), mock.patch.object(check_setup, "first_line", return_value=""):
            code, said = self.say()
        self.studio.engine.close = lambda: None
        self.assertEqual(code, 1)
        for words in ("no NVIDIA graphics card", "ffmpeg and ffprobe not found", "ComfyUI portable isn't", "missing in models", "Ollama isn't answering", "DramaBox isn't complete",
                      "won't be checked", "Set up Video Studio.bat"):
            self.assertIn(words, said)

    def test_model_files_are_found_once_they_are_there(self):
        for name in scene.NEEDS:
            file = Path(self.studio.root / "models" / name)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.touch()
        self.assertIn("ok    Film models", self.say()[1])


if __name__ == "__main__":
    unittest.main()
