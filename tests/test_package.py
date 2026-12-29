"""The filmasticai command installs over other people's folders: it may never lose a film, a setting or a file it doesn't know."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
HERE = (ROOT / "pyproject.toml").exists()  # an installed copy has the app, not the package around it
if HERE:
    import tomllib

    sys.path.insert(0, str(ROOT))
    from filmasticai import __version__, cli

APP = {"studio/server.py": "new server", "studio/scripts/1-test.json": "new script", "Start FilmasticAI.bat": "start", "Set up FilmasticAI.bat": "setup",
       "README.md": "new readme", "CHANGELOG.md": "# Changelog\n\n## 9.1.0\n"}
MINE = ("models/vae/a.safetensors", "Finished videos/film.mp4", "uploads/ann.png", "input/ann.png", "output/studio/film/job.json", "studio/scripts/my own.json",
        "logs/studio.log", "Start my film.bat")


def fill(folder, files):
    for name, text in files.items():
        file = folder / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")


def everything(folder):
    return {p.relative_to(folder).as_posix(): p.read_text(encoding="utf-8") for p in folder.rglob("*") if p.is_file()} if folder.exists() else {}


@unittest.skipUnless(HERE, "an installed copy has no package")
class Package(unittest.TestCase):
    def setUp(self):
        self.about = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def test_the_version_is_the_newest_one_in_the_changelog(self):
        self.assertEqual(__version__, cli.version_in(ROOT))
        self.assertEqual(self.about["tool"]["setuptools"]["dynamic"]["version"], {"attr": "filmasticai.__version__"})

    def test_it_holds_the_whole_app_and_nothing_big(self):
        listed = self.about["tool"]["setuptools"]["package-data"]["filmasticai.files"]
        found = {p.relative_to(ROOT).as_posix(): p.stat().st_size for pattern in listed for p in ROOT.glob(pattern)}
        for pattern in listed:
            self.assertTrue(list(ROOT.glob(pattern)), pattern)
        app = {p.relative_to(ROOT).as_posix() for p in [*(ROOT / "studio").rglob("*"), *ROOT.glob("*.bat"), *(ROOT / "tests").rglob("*")]
               if p.is_file() and not {"__pycache__", "sounds"} & set(p.parts)}
        self.assertEqual(app - set(found), set())
        self.assertEqual({Path(name).suffix for name in found}, {".bat", ".md", ".html", ".json", ".py", ".txt", ""})
        self.assertLess(sum(found.values()), 1_000_000)

    def test_the_readme_works_outside_github(self):
        links = re.findall(r"\]\(([^)]*)\)", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertGreater(len(links), 40)
        self.assertEqual([link for link in links if not link.startswith("https://")], [])
        for name in re.findall(r"https://raw\.githubusercontent\.com/pranavsaigandikota/FilmasticAI/main/([^)\s]+)", " ".join(links)):
            self.assertTrue((ROOT / name).is_file(), name)

    def test_the_options_of_the_setup_pass_through(self):
        known = set(re.findall(r'add_argument\("(--[\w-]+)"', (ROOT / "studio" / "setup.py").read_text(encoding="utf-8")))
        said = io.StringIO()
        with contextlib.redirect_stdout(said), self.assertRaises(SystemExit):
            cli.main(["setup", "--help"])
        self.assertEqual({o for o in known if o not in said.getvalue()}, set())

    def test_only_a_version_tag_is_uploaded_and_only_when_pypi_is_ready(self):
        text = (ROOT / ".github" / "workflows" / "publish.yml").read_text(encoding="utf-8")
        job = text[text.index("\n  publish:"):]
        self.assertIn("if: startsWith(github.ref, 'refs/tags/v') && vars.PYPI_READY == 'true'\n", job)
        self.assertEqual((text.count("id-token: write"), job.count("id-token: write"), text.count("secrets.")), (1, 1, 0))

    def test_the_command_starts_fast(self):
        out = subprocess.run([sys.executable, "-c", "import sys, filmasticai.cli; print(*sys.modules)"], cwd=ROOT, capture_output=True, text=True).stdout.split()
        self.assertIn("filmasticai.cli", out)
        self.assertEqual({"aiohttp", "urllib.request", "asyncio", "studio"} & set(out), set())


@unittest.skipUnless(HERE, "an installed copy has no package")
class Command(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = Path(t.name).resolve()
        self.home, self.ran, self.asked = self.t / "ann", [], []
        self.home.mkdir()
        fill(self.t / "files", APP)
        fill(self.t / "files", {"studio/__pycache__/server.pyc": "x"})
        self.windows, self.answer, self.registered = "Windows", "y", None

        def run(*command, folder, **options):
            self.ran.append(([str(c) for c in command], folder, options))
            return 7

        def answer(question):
            self.asked.append(question)
            return self.answer if "[y/N]" in question else ""

        for patch in (mock.patch.multiple(cli, FILES=self.t / "files", __version__="9.1.0", run=run, installed=lambda: self.registered),
                      mock.patch.object(cli.platform, "system", lambda: self.windows), mock.patch.object(cli.Path, "home", lambda: self.home),
                      mock.patch.dict(os.environ, {"LOCALAPPDATA": str(self.t / "local")}), mock.patch("builtins.input", answer)):
            patch.start()
            self.addCleanup(patch.stop)

    def say(self, *arguments, keyboard=True):
        said = io.StringIO()
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said), mock.patch.object(cli, "keyboard", lambda: keyboard):
            code = cli.main([str(a) for a in arguments])
        return code, said.getvalue()

    def an_old_install(self, folder, changelog="## 0.2.0\n"):
        fill(folder, {"studio/server.py": "old server", "README.md": "new readme", "CHANGELOG.md": changelog, **dict.fromkeys(MINE, "mine")})
        return folder

    def test_a_new_install(self):
        code, said = self.say("setup")
        folder = self.home / "FilmasticAI"
        self.assertEqual(code, 7)  # what the setup said
        self.assertEqual(everything(folder), APP)
        self.assertEqual(self.ran, [([str(folder / "Set up FilmasticAI.bat")], folder, {})])
        self.assertIn("130 GB", said)
        self.assertEqual(json.loads((self.t / "local/FilmasticAI/location.json").read_text(encoding="utf-8")), {"folder": str(folder)})

    def test_nothing_happens_without_a_yes(self):
        for self.answer, keyboard in (("", True), ("n", True), ("y", False)):
            self.assertEqual(self.say("setup", self.t / "films", keyboard=keyboard)[0], 1)
        self.assertEqual((self.ran, (self.t / "films").exists(), (self.t / "local").exists()), ([], False, False))

    def test_the_options_reach_the_setup(self):
        self.say("setup", self.t / "my films", "--programs-only", "--yes", keyboard=False)
        self.assertEqual(self.ran[0][0][1:], ["--yes", "--programs-only"])
        self.assertEqual(self.asked, [])

    def test_an_update_only_touches_the_apps_own_files(self):
        for how in ("remembered", "registered", "home", "old name"):
            with self.subTest(how):
                folder = self.an_old_install({"home": self.home / "FilmasticAI", "old name": self.home / "VideoStudio"}.get(how, self.t / how))
                if how == "remembered":
                    cli.remember(folder)
                self.registered = folder if how == "registered" else None
                code, said = self.say("setup", "--files-only")
                self.assertEqual((code, self.ran), (0, []))
                self.assertIn(f"Found FilmasticAI 0.2.0 in {folder}\nIt gets the app's own files of version 9.1.0: 2 to replace, 3 to add.", said)
                self.assertEqual(everything(folder), {**APP, **dict.fromkeys(MINE, "mine")})
                cli.note().unlink()
                (folder / "studio" / "server.py").unlink()

    def test_an_update_is_never_a_surprise(self):
        folder = self.an_old_install(self.home / "VideoStudio")
        before = everything(folder)
        self.answer = "n"
        self.assertEqual(self.say("setup")[0], 1)
        code, said = self.say("setup", "--yes", keyboard=False)  # it was found, but nobody named it
        self.assertEqual((code, everything(folder), self.ran), (1, before, []))
        self.assertIn("name the folder", said)
        self.assertEqual(self.say("setup", folder, "--yes", keyboard=False)[0], 7)
        self.assertEqual((folder / "studio/server.py").read_text(encoding="utf-8"), "new server")

    def test_a_second_run_changes_nothing(self):
        self.say("setup", "--files-only")
        folder = self.home / "FilmasticAI"
        (folder / "README.md").write_bytes(b"new readme")
        (folder / "CHANGELOG.md").write_bytes(b"# Changelog\r\n\r\n## 9.1.0\r\n")  # the same words with other line ends
        self.asked.clear()
        code, said = self.say("setup", "--files-only")
        self.assertEqual((code, self.asked), (0, []))
        self.assertIn("is up to date", said)
        self.assertIn(b"\r\n", (folder / "CHANGELOG.md").read_bytes())

    def test_a_newer_install_and_a_git_clone_are_left_alone(self):
        newer, clone = self.an_old_install(self.t / "newer", "## 9.10.0\n"), self.an_old_install(self.t / "clone")
        (clone / ".git").mkdir()
        for folder in (newer, clone):
            before = everything(folder)
            self.assertEqual(self.say("setup", folder, "--files-only")[0], 0)
            self.assertEqual(everything(folder), before)

    def test_a_folder_with_other_things_is_refused(self):
        fill(self.t / "work", {"README.md": "my own project"})
        fill(self.t, {"a file": ""})
        for folder in (self.t / "work", self.t / "a file", *([r"\\server\films"] if sys.platform == "win32" else [])):
            self.assertEqual(self.say("setup", folder, "--yes")[0], 1)
        self.assertEqual(everything(self.t / "work"), {"README.md": "my own project"})

    def test_models_left_by_an_uninstall_are_used_again(self):
        fill(self.home / "VideoStudio", {"models/vae/a.safetensors": "mine"})
        self.say("setup")
        self.assertEqual(everything(self.home / "VideoStudio"), {**APP, "models/vae/a.safetensors": "mine"})

    def test_a_disk_that_is_not_there_is_mentioned(self):
        cli.remember(self.t / "gone")
        self.answer = "n"
        self.assertIn(f"FilmasticAI was in {self.t / 'gone'}, but it isn't there now", self.say("setup")[1])
        self.assertIn("but it isn't there now", self.say("start")[1])

    def test_a_write_that_fails_ends_in_a_clear_message(self):
        with mock.patch.object(cli.shutil, "copyfile", side_effect=PermissionError(13, "Permission denied")):
            code, said = self.say("setup", self.t / "films", "--yes")
        self.assertEqual((code, self.ran, cli.remembered(), everything(self.t / "films")), (1, [], None, {}))
        self.assertIn("could not be written: Permission denied", said)

    def test_start_stop_and_check(self):
        folder = self.an_old_install(self.t / "films")
        for name in ("start", "stop", "check"):
            self.assertIn("isn't set up yet", self.say(name)[1])
            self.assertIn("the programs it needs aren't there yet", self.say(name, "--folder", folder)[1])
        self.assertEqual(self.ran, [])
        fill(folder, {cli.PYTHON.as_posix(): "", "Start Video Studio.bat": "old name"})
        python = str(folder / cli.PYTHON)
        cli.remember(folder)
        self.assertIn("To update it to 9.1.0", self.say("start")[1])
        self.say("stop")
        self.say("check")
        self.assertEqual([r[:2] for r in self.ran], [([str(folder / "Start Video Studio.bat")], folder), ([python, "-s", "stop_safely.py"], folder / "studio"),
                                                     ([python, "-s", "-X", "utf8", str(Path("studio/check_setup.py"))], folder)])

    def test_looking_at_the_links_copies_nothing(self):
        self.assertIn("isn't set up yet", self.say("setup", "--check-links")[1])
        folder = self.an_old_install(self.t / "films")
        fill(folder, {"Set up Video Studio.bat": ""})
        before = everything(folder)
        self.say("setup", folder, "--check-links")
        self.assertEqual((self.ran, everything(folder)), ([([str(folder / "Set up Video Studio.bat"), "--check-links"], folder, {})], before))

    def test_other_systems_get_a_clear_answer(self):
        for self.windows in ("Linux", "Darwin"):
            for name in ("setup", "start", "stop", "check"):
                code, said = self.say(name)
                self.assertEqual(code, 1)
                self.assertIn(f"only runs on Windows 10 or 11, not on {self.windows}", said)
        self.assertEqual((self.ran, everything(self.home)), ([], {}))


if __name__ == "__main__":
    unittest.main()
