"""Person swap: a clip is filmed in overlapping pieces, so the maths has to cover every frame exactly once."""
import unittest

from fakes import Studio, ffmpeg

import engine
import swap


class Maths(unittest.TestCase):
    def test_the_segments_cover_every_frame_without_an_extra_one(self):
        for frames in range(1, 800):
            n = swap.segment_count(frames)
            covered = swap.SEGMENT + swap.STEP * (n - 1)
            self.assertGreaterEqual(covered, frames)
            self.assertTrue(n == 1 or covered - swap.STEP < frames)

    def test_the_size_keeps_the_shape_and_fits_the_model(self):
        self.assertEqual(swap.fit(1920, 1080, "512p"), (896, 512))
        self.assertEqual(swap.fit(1080, 1920, "512p"), (512, 896))
        for size in ((640, 480), (4000, 1000), (333, 777)):
            self.assertTrue(all(v % 32 == 0 and v >= 256 for v in swap.fit(*size, "704p")))


class Clip(unittest.TestCase):
    def setUp(self):
        self.studio = Studio()
        self.addCleanup(self.studio.close)
        self.clip, self.photo = self.studio.root / "clip.mp4", self.studio.root / "photo.png"
        ffmpeg("-f", "lavfi", "-i", "testsrc=s=640x360:r=30:d=5", self.clip)
        ffmpeg("-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1", self.photo)

    def test_the_driving_clip_has_exactly_the_frames_the_segments_need(self):
        job = swap.SwapJob("s", self.clip, self.photo, "person", seconds=5)
        self.assertEqual(job.count, 2)
        _, full = job.prepare()
        frames = engine.run(["ffprobe", "-v", "error", "-count_frames", "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", full])
        self.assertEqual(int(frames.strip().strip(",")), swap.SEGMENT + swap.STEP)

    def test_impossible_settings_are_refused(self):
        for wrong in ({"fps": 0}, {"fps": 500}, {"start": -1}, {"seconds": 0}, {"seconds": 9999}, {"start": 60}, {"quality": "8k"}):
            with self.assertRaises(engine.StudioError, msg=wrong):
                swap.SwapJob("s", self.clip, self.photo, "person", **wrong)

    def test_a_file_without_a_picture_is_refused(self):
        ffmpeg("-f", "lavfi", "-i", "sine=d=1", self.studio.root / "sound.wav")
        with self.assertRaisesRegex(engine.StudioError, "no video"):
            swap.SwapJob("s", self.studio.root / "sound.wav", self.photo, "person")


if __name__ == "__main__":
    unittest.main()
