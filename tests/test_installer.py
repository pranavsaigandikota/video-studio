"""The setup downloads 160 GB on somebody else's connection: it has to survive cuts, damage and full stops, and keep their token safe."""
import contextlib
import hashlib
import io
import json
import re
import tempfile
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import fakes  # noqa: F401  (finds the app's code)
import engine
import setup

DATA = bytes(range(256)) * 160


class Shop(BaseHTTPRequestHandler):
    """A download server that can cut the connection, send rubbish, or ask for a token."""
    def do_GET(self):
        s = self.server
        s.asked.append((self.path, self.headers.get("Range"), self.headers.get("Authorization")))
        if self.path == "/gone":
            return self.send_error(404)
        if self.path == "/locked":
            return self.send_error(401)
        if self.path == "/busy" and len(s.asked) < 3:
            return self.send_error(503)
        start = int(re.search(r"\d+", self.headers.get("Range") or "0")[0]) if self.path != "/stubborn" else 0
        body = DATA[start:]
        if self.path == "/damaged" and len(s.asked) < 2:
            body = bytes(len(body))
        self.send_response(206 if start else 200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body[:15_000] if self.path in ("/cut", "/stubborn") and len(s.asked) < 3 else body)

    def log_message(self, *_):
        pass


class Downloads(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.shop = ThreadingHTTPServer(("127.0.0.1", 0), Shop)
        self.shop.asked = []
        threading.Thread(target=self.shop.serve_forever, daemon=True).start()
        self.addCleanup(self.shop.server_close)
        self.addCleanup(self.shop.shutdown)
        patch = mock.patch.object(setup, "ROOT", self.root)
        patch.start()
        self.addCleanup(patch.stop)

    def get(self, what, **more):
        with contextlib.redirect_stdout(io.StringIO()):
            return setup.download({"to": "models/vae/a.bin", "url": f"http://127.0.0.1:{self.shop.server_port}/{what}", "size": len(DATA),
                                   "sha256": hashlib.sha256(DATA).hexdigest(), **more}, pause=0)

    def test_a_cut_connection_carries_on_where_it_stopped(self):
        self.assertEqual(self.get("cut").read_bytes(), DATA)
        self.assertEqual([r for _, r, _ in self.shop.asked], [None, "bytes=15000-", "bytes=30000-"])

    def test_the_next_run_carries_on_too(self):
        part = self.root / "models/vae/a.bin.part"
        part.parent.mkdir(parents=True)
        part.write_bytes(DATA[:1000])
        self.assertEqual(self.get("fine").read_bytes(), DATA)
        self.assertEqual(self.shop.asked[0][1], "bytes=1000-")

    def test_a_server_that_starts_over_does_not_double_the_file(self):
        self.assertEqual(self.get("stubborn").read_bytes(), DATA)

    def test_a_damaged_file_is_never_kept(self):
        self.assertEqual(self.get("damaged").read_bytes(), DATA)
        self.assertEqual(len(self.shop.asked), 2)

    def test_a_wrong_file_ends_in_a_clear_message(self):
        with self.assertRaisesRegex(setup.Stop, "could not be downloaded: it arrived damaged"):
            self.get("fine", sha256="0" * 64)
        self.assertEqual(list((self.root / "models/vae").iterdir()), [])

    def test_a_busy_server_gets_another_try(self):
        self.assertEqual(self.get("busy").read_bytes(), DATA)

    def test_a_missing_file_and_a_licence_page_are_told_apart(self):
        with self.assertRaisesRegex(setup.Stop, "isn't at its address"):
            self.get("gone")
        with self.assertRaisesRegex(setup.NeedsAccess, "licence page"):
            self.get("locked", page="licence page")
        self.assertEqual(len(self.shop.asked), 2)  # trying again wouldn't help

    def test_what_is_there_is_left_alone(self):
        file = self.root / "models/vae/a.bin"
        file.parent.mkdir(parents=True)
        file.write_bytes(b"mine")
        self.assertEqual(self.get("fine").read_bytes(), b"mine")
        self.assertEqual(self.shop.asked, [])

    def test_small_files_are_checked_by_their_git_hash(self):
        right = hashlib.sha1(f"blob {len(DATA)}\0".encode() + DATA).hexdigest()
        file = self.root / "a"
        file.write_bytes(DATA)
        self.assertTrue(setup.checksum(file, {"git_sha1": right}))
        self.assertFalse(setup.checksum(file, {"git_sha1": "0" * 40}))


class Rules(unittest.TestCase):
    def test_the_token_only_goes_to_hugging_face(self):
        there = setup.request("https://huggingface.co/a", "secret")
        self.assertEqual(there.unredirected_hdrs, {"Authorization": "Bearer secret"})  # not repeated when the address points elsewhere
        self.assertNotIn("Authorization", there.headers)
        self.assertEqual(setup.request("https://github.com/a", "secret").unredirected_hdrs, {})

    def test_every_download_has_a_fixed_version_and_a_checksum(self):
        files = json.loads((setup.HERE / "files.json").read_text(encoding="utf-8"))
        for f in files:
            self.assertTrue(f.get("sha256") or f.get("git_sha1"), f["to"])
            self.assertRegex(f["url"], r"/resolve/[0-9a-f]{40}/|/releases/download/|/raw/[0-9a-f]{40}/")
        self.assertEqual(len(files), len({f["to"] for f in files}))

    def test_the_setup_gets_every_model_the_app_asks_for(self):
        import scene
        import swap
        got = {part: {f["to"].removeprefix("models/") for f in setup.listed(part)} for part in ("base", "h3", "swap")}
        self.assertEqual(set(scene.NEEDS) - got["base"], set())
        self.assertEqual(set(scene.H3), got["h3"])
        self.assertEqual(set(swap.NEEDS) - got["swap"] - got["base"], set())

    def test_no_card_is_turned_away(self):
        def card(smi, names=""):
            def run(command, **_):
                if command[0] == "nvidia-smi":
                    if smi is None:
                        raise OSError
                    return mock.Mock(stdout=smi)
                return mock.Mock(stdout=names)
            with mock.patch.object(setup.subprocess, "run", run):
                return setup.graphics_card()
        parts = {f["part"] for f in json.loads((setup.HERE / "files.json").read_text(encoding="utf-8"))}
        for smi, names, maker, older in (("NVIDIA GeForce RTX 4070 Ti SUPER, 16376, 8.9\n", "", "nvidia", False), ("NVIDIA GeForce GTX 1080, 8192, 6.1\n", "", "nvidia", True),
                                         (None, "AMD Radeon RX 9070 XT\n", "amd", False), (None, "Intel(R) Arc(TM) B580 Graphics\n", "intel", False),
                                         (None, "", "nvidia", False), ("NVIDIA GeForce RTX 3050, 4096, 8.6\nNVIDIA GeForce RTX 5090, 32607, 12.0\n", "", "nvidia", False)):
            found = card(smi, names)
            self.assertEqual((found[0], found[3]), (maker, older))
            self.assertIn("comfy_" + maker + ("_cu126" if older else ""), parts)
        self.assertEqual(round(found[2]), 32)  # the bigger of two cards

    def test_smaller_cards_get_a_smaller_writer(self):
        self.assertEqual([setup.writer_for(m) for m in (24, 15.99, 12, 8, None)],
                         ["qwen3.8:27b", "qwen3.8:27b", "gemma4:12b", "qwen3-vl:8b-instruct", "qwen3-vl:8b-instruct"])

    def test_h3_is_never_taken_without_an_answer(self):
        with mock.patch.object(setup.sys, "stdin", io.StringIO("")):
            self.assertFalse(setup.ask("H3?", False, None))
        with mock.patch.object(setup.sys, "stdin", mock.Mock(isatty=lambda: True)):
            for said, default, means in (("", False, False), ("y", False, True), ("Yes", False, True), ("", True, True), ("n", True, False)):
                with mock.patch("builtins.input", return_value=said):
                    self.assertEqual(setup.ask("H3?", default, None), means)

    def test_a_zip_loses_its_outer_folder(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            with zipfile.ZipFile(t / "a.zip", "w") as z:
                z.writestr("ffmpeg-9.1/bin/ffmpeg.exe", "x")
            setup.unzip(t / "a.zip", t / "tools")
            self.assertTrue((t / "tools/bin/ffmpeg.exe").exists())
            self.assertEqual(sorted(p.name for p in t.iterdir()), ["a.zip", "tools"])

    def test_the_voices_are_found_in_an_earlier_install(self):
        self.assertIn(engine.BOX, (engine.OLD_BOX, engine.ROOT / "tools" / "dramabox"))


if __name__ == "__main__":
    unittest.main()
