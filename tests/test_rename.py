"""The app was called Video Studio until 0.1.1. An update has to find that install, keep what is in it, and leave nothing twice."""
import os
import re
import unittest
from pathlib import Path
from unittest import mock

import fakes  # noqa: F401  (finds the app's code)
import engine

ROOT = Path(__file__).resolve().parent.parent
SETUP = ROOT / "installer" / "FilmasticAI.iss"
OLD = re.compile(r"video[ _-]?studio", re.I)
# These explain the change or handle what an old install left behind
MAY_SAY_IT = {"README.md", "CHANGELOG.md", "HOW TO USE.md", ".github/release-notes.md", ".github/workflows/tests.yml", "installer/FilmasticAI.iss",
              "installer/test_update.ps1", "filmasticai/cli.py", "studio/engine.py", "tests/test_film.py", "tests/test_package.py", "tests/test_rename.py"}


class Settings(unittest.TestCase):
    def test_old_names_still_count_and_new_ones_win(self):
        for there, wanted in (({}, ""), ({"VIDEO_STUDIO_FILM_WITH": "ltx"}, "ltx"), ({"FILMASTIC_FILM_WITH": "ltx"}, "ltx"),
                              ({"FILMASTIC_FILM_WITH": "new", "VIDEO_STUDIO_FILM_WITH": "old"}, "new")):
            with mock.patch.dict(os.environ, there, clear=True):
                self.assertEqual(engine.setting("FILM_WITH"), wanted)


@unittest.skipUnless(SETUP.exists(), "an installed copy has no installer folder")
class Update(unittest.TestCase):
    def setUp(self):
        self.text = SETUP.read_text(encoding="utf-8")

    def part(self, name):
        inside = re.search(rf"^\[{name}\]\n(.*?)(?=^\[|\Z)", self.text, re.M | re.S)[1]
        return [line for line in inside.splitlines() if line and not line.startswith(";")]

    def test_windows_still_knows_it_as_the_same_program(self):
        self.assertIn("AppId={{B5B4B0E9-7C1D-4C7E-9D0B-56E1F2A7C0D4}", self.part("Setup"))
        self.assertNotIn("UsePreviousAppDir=no", self.text)  # an update stays in its folder

    def test_only_the_old_shortcuts_and_starters_are_removed(self):
        gone = [re.fullmatch(r'Type: (\w+); Name: "([^"*?]+)"', line) for line in self.part("InstallDelete")]
        self.assertTrue(all(gone))
        menu = r"{autoprograms}\Video Studio"
        self.assertEqual({m[2] for m in gone if m[1] == "files"},
                         {rf"{{app}}\{verb} Video Studio.bat" for verb in ("Set up", "Start", "Stop")} | {r"{autodesktop}\Video Studio.lnk"}
                         | {rf"{menu}\{name}.lnk" for name in ("Video Studio", "Stop Video Studio", "Set up or repair Video Studio", "How to use Video Studio")})
        self.assertEqual([m[2] for m in gone if m[1] != "files"], [menu])
        self.assertEqual({m[1] for m in gone}, {"files", "dirifempty"})

    def test_every_shortcut_leads_to_a_file(self):
        names = re.findall(r'Filename: "\{app\}\\([^"]+)"', self.text)
        self.assertGreater(len(names), 4)
        for name in names:
            self.assertTrue((ROOT / name).is_file(), name)

    def test_the_old_name_is_only_where_it_is_needed(self):
        files = [p for p in ROOT.iterdir() if p.suffix in (".bat", ".md") or p.name == ".gitignore"]
        files += [p for folder in (".github", "filmasticai", "installer", "studio", "tests") for p in (ROOT / folder).rglob("*")
                  if p.suffix in (".py", ".html", ".json", ".txt", ".md", ".yml", ".iss", ".ps1")]
        found = {p.relative_to(ROOT).as_posix() for p in files if OLD.search(p.name) or OLD.search(p.read_text(encoding="utf-8"))}
        self.assertEqual(found - MAY_SAY_IT, set())


if __name__ == "__main__":
    unittest.main()
