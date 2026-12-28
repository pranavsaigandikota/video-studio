"""The app's queue, heat guard and web interface: one broken job, a locked file or a busy engine must not take the rest down."""
import json
import threading
import time
import unittest
from unittest import mock

from aiohttp import FormData
from aiohttp.test_utils import TestClient, TestServer
from fakes import Studio

import brain
import engine
import scene
import server
import swap


def until(true, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if true():
            return True
        time.sleep(0.01)
    return False


class Film:
    """A film that is finished at once, or goes wrong in a chosen way."""
    count, problem = 1, None

    def __init__(self, work, staged):
        self.work, self.staged = work, staged

    def parts(self):
        return []

    def run(self, progress, stop):
        if self.problem:
            raise self.problem
        progress(1, 1)
        self.work.mkdir(parents=True, exist_ok=True)
        (self.work / "final.mp4").write_bytes(b"film")
        return self.work / "final.mp4"


class Base(unittest.TestCase):
    def setUp(self):
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        root = self.studio.root
        for name, value in (("JOBS", root / "output" / "studio"), ("UPLOADS", root / "uploads"), ("SHOWCASE", root / "finished"),
                            ("jobs", {}), ("todo", server.queue.Queue()), ("heat", {"now": None, "paused": None})):
            self.studio.set(server, name, value)
        server.JOBS.mkdir(parents=True)
        self.film = Film(server.JOBS / "a", root / "input" / "studio" / "a")
        self.studio.set(server, "build", lambda job: self.film)
        server.log.disabled = True
        self.addCleanup(setattr, server.log, "disabled", False)

    def job(self, name="a", state="new", **more):
        job = {"id": name, "kind": "scene", "title": name, "settings": {"script": {"secret": "x" * 5000}}, "created": time.time(), "state": state, "action": "",
               "cancel": False, "done": 0, "total": 1, "message": "", "previews": [], "parts": [], "result": None, "file": None, **more}
        server.jobs[name] = job
        server.save(job)
        return job

    def start_queue(self):
        threading.Thread(target=server.work, daemon=True).start()


class Queue(Base):
    def test_a_job_runs_to_the_end_and_clears_its_working_copies(self):
        job = self.job()
        self.film.staged.mkdir(parents=True)
        self.start_queue()
        server.enqueue(job, "render")
        self.assertTrue(until(lambda: job["state"] == "done"), job)
        self.assertTrue(until(lambda: json.loads((server.JOBS / "a" / "job.json").read_text())["state"] == "done"))
        self.assertTrue(until(lambda: not self.film.staged.exists()))

    def test_a_crash_in_one_job_does_not_stop_the_next(self):
        self.film.problem = ZeroDivisionError("bug")
        a, b = self.job("a"), self.job("b")
        self.start_queue()
        server.enqueue(a, "render")
        self.assertTrue(until(lambda: a["state"] == "failed"))
        self.film.problem = None
        server.enqueue(b, "render")
        self.assertTrue(until(lambda: b["state"] == "done"), b)

    def test_the_queue_survives_when_nothing_can_be_saved(self):
        a, b, real = self.job("a"), self.job("b"), server.save

        def full(job):
            if job["id"] == "a" and job["state"] != "waiting":
                raise OSError("disk full")
            real(job)
        self.studio.set(server, "save", full)
        self.start_queue()
        server.enqueue(a, "render")
        server.enqueue(b, "render")
        self.assertTrue(until(lambda: b["state"] == "done"), b)
        self.assertEqual(a["state"], "failed")

    def test_a_full_disk_is_reported_before_the_work_starts(self):
        job = self.job()
        with mock.patch.object(server.shutil, "disk_usage", return_value=mock.Mock(free=10)):
            server.perform(job)
        self.assertIn("disk is almost full", job["message"])

    def test_interrupted_jobs_are_stopped_after_a_restart_also_on_disk(self):
        self.job("a", state="working")
        server.jobs.clear()
        server.load()
        self.assertEqual(server.jobs["a"]["state"], "stopped")
        self.assertEqual(json.loads((server.JOBS / "a" / "job.json").read_text())["state"], "stopped")

    def test_links_to_pictures_that_are_gone_are_dropped(self):
        (server.JOBS / "a").mkdir()
        (server.JOBS / "a" / "still_000.png").write_bytes(b"picture")
        self.job("a", state="stopped", parts=[{"still": "/media/a/still_000.png?v=1", "clip": "/media/a/shot_000.mp4?v=1", "note": ""}])
        server.jobs.clear()
        server.load()
        self.assertEqual(server.jobs["a"]["parts"], [{"still": "/media/a/still_000.png?v=1", "clip": None, "note": ""}])

    def test_a_damaged_job_file_is_skipped(self):
        self.job("a")
        (server.JOBS / "b").mkdir()
        (server.JOBS / "b" / "job.json").write_text('{"id": "b", "sta')
        server.jobs.clear()
        server.load()
        self.assertEqual(list(server.jobs), ["a"])


class Cooling(Base):  # apart from Heat, whose endless guard would interfere
    def test_the_next_job_waits_until_the_card_has_cooled(self):
        self.studio.set(server, "wait_for_the_card", lambda job, real=server.wait_for_the_card: real(job, 0.01))
        a, b = self.job("a", state="stopped"), self.job("b")
        server.heat["paused"] = "a"
        self.start_queue()
        server.enqueue(b, "render")
        self.assertTrue(until(lambda: "cool down" in b["message"]), b)
        self.assertEqual(b["state"], "waiting")
        server.HeatGuard().look(50)
        self.assertTrue(until(lambda: a["state"] == b["state"] == "done"), (a, b))

    def test_a_paused_job_that_is_deleted_does_not_block_the_others(self):
        server.heat["paused"] = "gone"
        server.HeatGuard().look(80)
        self.assertIsNone(server.heat["paused"])


class Heat(Base):
    def test_pauses_a_hot_card_and_carries_on_once_it_is_cool(self):
        job, guard = self.job(state="working"), server.HeatGuard()
        for _ in range(2):
            guard.look(server.HOT)
        self.assertFalse(job["cancel"], "one short peak is no reason to stop")
        guard.look(server.HOT)
        self.assertTrue(job["cancel"])
        job["state"] = "stopped"
        guard.look(server.COOL + 5)
        self.assertEqual(job["state"], "stopped")
        guard.look(server.COOL)
        self.assertEqual(job["state"], "waiting")
        self.assertIsNone(server.heat["paused"])

    def test_an_unreadable_sensor_neither_pauses_nor_continues(self):
        job, guard = self.job(state="working"), server.HeatGuard()
        for _ in range(5):
            guard.look(None)
        self.assertFalse(job["cancel"])

    def test_the_guard_keeps_watching_after_an_error(self):
        seen = []

        def read():
            seen.append(1)
            if len(seen) == 1:
                raise PermissionError("file in use")
            return 40.0
        threading.Thread(target=server.watch_heat, args=(read, 0.01), daemon=True).start()
        self.assertTrue(until(lambda: server.heat["now"] == 40.0))


class Web(Base, unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.asked = []

        def slow():
            self.asked.append(1)
            time.sleep(0.5)
            return []
        for module in (brain, scene, swap):
            self.studio.set(module, "missing", slow if module is brain else lambda: [])
        self.studio.set(server, "engine_state", server.Glance(server.engine_up, 4))
        self.studio.set(server, "gaps", server.Glance(lambda: {"swap": swap.missing(), "scene": scene.missing(), "writer": brain.missing()}, 15))
        self.web = TestClient(TestServer(server.make_app(), host="127.0.0.1"))
        await self.web.start_server()
        self.addAsyncCleanup(self.web.close)
        self.studio.set(server, "ALLOWED_HOSTS", {f"127.0.0.1:{self.web.port}"})

    async def test_the_state_leaves_out_what_the_page_does_not_need(self):
        self.job()
        said = await (await self.web.get("/api/state")).json()
        self.assertTrue(said["comfy"])
        self.assertNotIn("settings", said["jobs"][0])

    async def test_many_open_pages_ask_a_slow_program_only_once(self):
        answers = await server.asyncio.gather(*(self.web.get("/api/state") for _ in range(20)))
        self.assertEqual({r.status for r in answers}, {200})
        self.assertEqual(len(self.asked), 1)

    async def test_other_websites_are_refused(self):
        self.assertEqual((await self.web.get("/api/state", headers={"Origin": "https://example.com"})).status, 403)
        self.assertEqual((await self.web.get("/api/state", headers={"Host": "example.com"})).status, 403)

    async def test_only_finished_pictures_and_films_are_served(self):
        self.job()
        (server.JOBS / "a" / "x.png").write_bytes(b"picture")
        self.assertEqual((await self.web.get("/media/a/x.png")).status, 200)
        for path in ("a/job.json", "..%2f..%2finput%2fx.png", "%2e%2e/%2e%2e/x.png"):
            self.assertEqual((await self.web.get(f"/media/{path}")).status, 404, path)

    async def test_a_photo_needs_consent(self):
        form = FormData()
        form.add_field("idea", "Two friends argue about a bicycle")
        form.add_field("people", json.dumps([{"name": "Ann"}]))
        form.add_field("photo_0", b"picture", filename="ann.png")
        r = await self.web.post("/api/make", data=form)
        self.assertEqual(r.status, 400)
        self.assertIn("Confirm", (await r.json())["error"])

    async def test_a_draft_is_asked_for_in_the_form_and_reaches_the_film(self):
        self.studio.set(server, "enqueue", lambda *_: None)
        for speed, wanted in (("draft", True), ("best", False)):
            form = FormData()
            form.add_field("idea", "Two friends argue about a bicycle")
            form.add_field("speed", speed)
            form.add_field("people", json.dumps([{"name": "Ann"}]))
            form.add_field("photo_0", b"picture", filename="ann.png")  # a file makes it a real form, as the page sends it
            form.add_field("consent", "yes")
            made = await (await self.web.post("/api/make", data=form)).json()
            self.assertIn("id", made, made)
            self.assertEqual(server.jobs[made["id"]]["settings"]["brief"]["draft"], wanted)

    async def test_a_card_under_16_gb_is_offered_drafts_first(self):
        for answer, wanted in (("8192\n", True), ("16376\n", False), ("12288\n24564\n", False), ("", False)):
            self.studio.set(server.subprocess, "run", lambda *_a, answer=answer, **_k: mock.Mock(stdout=answer))
            self.assertEqual(server.small_card(), wanted, answer)
        self.studio.set(server, "SMALL_CARD", True)
        self.assertTrue((await (await self.web.get("/api/state")).json())["small_card"])

    async def test_a_request_that_is_no_form_is_refused_politely(self):
        self.assertEqual((await self.web.post("/api/make", data=b"idea=x", headers={"Content-Type": "text/plain"})).status, 400)

    async def test_stop_only_touches_a_job_that_is_still_going(self):
        busy, done = self.job("a", state="working"), self.job("b", state="done", message="Finished in 5 min")
        for name in "ab":
            await self.web.post(f"/api/job/{name}/cancel")
        self.assertEqual((busy["cancel"], busy["message"]), (True, "Stopping"))
        self.assertEqual((done["cancel"], done["message"]), (False, "Finished in 5 min"))

    async def test_a_busy_job_cannot_be_queued_twice(self):
        self.job(state="working")
        r = await self.web.post("/api/job/a/render", json={})
        self.assertEqual(r.status, 400)

    async def test_a_file_path_in_a_script_is_not_opened(self):
        form = FormData(default_to_multipart=True)
        form.add_field("script", json.dumps({"cast": [{"name": "Ann", "photo": "C:/private/me.png"}], "shots": [{"cast": ["Ann"]}]}))
        form.add_field("consent", "yes")
        r = await self.web.post("/api/scene", data=form)
        self.assertEqual(r.status, 400)
        self.assertIn("Upload", (await r.json())["error"])


if __name__ == "__main__":
    unittest.main()
