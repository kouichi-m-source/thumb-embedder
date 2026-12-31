import csv
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SDL_AUDIODRIVER", "dummy")  # 音声機器がない環境でも動かす

from PIL import Image

import core
import settings

FFMPEG = core.find_tool("ffmpeg")
FFPROBE = core.find_tool("ffprobe")


def make(*args):
    subprocess.run([FFMPEG, "-v", "error", "-y", *map(str, args)], check=True)


class CoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.video = self.dir / "動画 テスト.mp4"
        make("-f", "lavfi", "-i", "testsrc=d=4:s=322x240:r=30", "-f", "lavfi", "-i", "sine=d=4",
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", self.video)
        self.red = self.picture("red.jpg", "red")
        self.blue = self.picture("blue.webp", "blue")

    def tearDown(self):
        self.tmp.cleanup()

    def picture(self, name, color):
        path = self.dir / name
        Image.new("RGB", (160, 120), color).save(path)
        return path

    def embed(self, video, image, out):
        ok, message = core.embed_thumbnail(FFMPEG, FFPROBE, video, image, out)
        self.assertTrue(ok, message)
        return core.probe(FFPROBE, out)["streams"]

    def cover_color(self, video):
        out = self.dir / "cover.png"
        index = next(s["index"] for s in core.probe(FFPROBE, video)["streams"] if core.is_cover(s))
        make("-i", video, "-map", f"0:{index}", "-frames:v", "1", out)
        with Image.open(out) as im:
            return im.convert("RGB").getpixel((5, 5))

    def test_replaces_old_thumbnail_and_accepts_webp(self):
        once, twice = self.dir / "once.mp4", self.dir / "twice.mp4"
        self.embed(self.video, self.red, once)
        streams = self.embed(once, self.blue, twice)
        self.assertEqual(sum(s["codec_type"] == "video" for s in streams), 2)
        self.assertEqual(sum(core.is_cover(s) for s in streams), 1)
        r, _g, b = self.cover_color(twice)
        self.assertTrue(b > 200 and r < 60)

    def test_mov_becomes_mp4_with_thumbnail(self):
        mov = self.dir / "clip.mov"
        make("-i", self.video, "-c:v", "copy", "-c:a", "pcm_s16le", "-timecode", "00:00:00:00", mov)
        out = self.dir / "out" / core.output_names([mov])[mov]
        streams = self.embed(mov, self.red, out)
        self.assertEqual(out.name, "clip.mp4")
        self.assertIn("aac", [s.get("codec_name") for s in streams])
        self.assertEqual(core.check_attached_pic(FFPROBE, out), "あり")

    def test_source_is_never_overwritten(self):
        before = self.video.read_bytes()
        ok, _ = core.embed_thumbnail(FFMPEG, FFPROBE, self.video, self.red, self.video)
        self.assertFalse(ok)
        self.assertEqual(self.video.read_bytes(), before)

    def test_output_names_do_not_collide(self):
        videos = [Path("a.mov"), Path("A.mp4"), Path("a_mov.mp4")]
        names = core.output_names(videos)
        self.assertEqual(len({n.lower() for n in names.values()}), 3)

    def test_capture_matches_video(self):
        info = core.video_info(FFPROBE, self.video)
        path = core.capture_path(self.dir, self.video, 1.5)
        core.extract_frame(FFMPEG, self.video, 1.5, info["frame"], path)
        self.assertEqual(path.name, "動画 テスト - frame at 0m01s500.jpg")
        row = core.match_images(self.dir, self.dir)[0]
        self.assertEqual(row["selected"], path)
        self.assertNotEqual(core.capture_path(self.dir, self.video, 1.5), path)

    def test_image_label(self):
        video = Path("movie.mp4")
        self.assertEqual(core.image_label(Path("movie - frame at 1m23s456.jpg"), video), "1m23s456")
        self.assertEqual(core.image_label(Path("other.jpg"), video), "other.jpg")

    def test_log_does_not_start_formulas(self):
        row = dict.fromkeys(core.LOG_FIELDS, "ok")
        row["video"] = "=1+1.mp4"
        row["image"] = "-a.jpg"
        path = self.dir / "log.csv"
        core.write_log(path, [row])
        with path.open(encoding="utf-8-sig", newline="") as f:
            saved = next(csv.DictReader(f))
        self.assertEqual((saved["video"], saved["image"], saved["result"]), ("'=1+1.mp4", "'-a.jpg", "ok"))

    def test_rotated_video(self):
        rotated = self.dir / "rotated.mp4"
        make("-display_rotation", "90", "-i", self.video, "-c", "copy", rotated)
        info = core.video_info(FFPROBE, rotated)
        self.assertEqual((info["width"], info["height"]), (240, 322))
        shot = self.dir / "shot.jpg"
        core.extract_frame(FFMPEG, rotated, 1.0, info["frame"], shot)
        with Image.open(shot) as im:
            self.assertEqual(im.size, (240, 322))


class PlayerTest(unittest.TestCase):
    """再生画面を実際に開いて操作する。"""

    def test_play_pause_seek_capture(self):
        import tkinter as tk

        from player import PlayerWindow

        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            video = folder / "v.mp4"
            make("-f", "lavfi", "-i", "testsrc=d=6:s=322x240:r=30", "-f", "lavfi", "-i", "sine=d=6",
                 "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", video)
            root = tk.Tk()
            saved = []
            window = PlayerWindow(root, FFMPEG, FFPROBE, video, folder, saved.append)

            def wait(seconds):
                end = time.time() + seconds
                while time.time() < end:
                    root.update()
                    time.sleep(0.005)

            wait(1.5)
            self.assertGreater(window.position, 0.5)
            window.toggle()  # 停止
            stopped = window.position
            window.step(window.info["frame"])
            wait(0.5)
            self.assertAlmostEqual(window.position, stopped + 1 / 30, places=2)
            window.step(2.0)
            window.capture()
            self.assertTrue(saved and saved[0].exists())
            root.update()
            self.assertTrue(window.notice.winfo_ismapped())
            self.assertIn(saved[0].name, window.notice.cget("text"))
            wait(4.5)
            self.assertFalse(window.notice.winfo_ismapped())
            target = window.position
            window.toggle()  # 再開
            wait(1.0)
            self.assertTrue(target - 0.1 < window.position < target + 2.0, (target, window.position))
            window.step(5)  # 末尾近くへ
            end = time.time() + 8  # 末尾の判定には少し時間がかかることがある
            while window.playing and time.time() < end:
                wait(0.1)
            self.assertFalse(window.playing)
            window.toggle()  # 先頭から再生し直す
            wait(1.0)
            self.assertLess(window.position, 2.0)
            window.destroy()
            root.destroy()


class PickerTest(unittest.TestCase):
    def test_shows_candidates_and_returns_choice(self):
        import tkinter as tk

        from picker import ImagePicker

        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            video = folder / "v.mp4"
            paths = [folder / f"v - frame at {n}.jpg" for n in range(3)]
            for path in paths[:2]:
                Image.new("RGB", (320, 240), "red").save(path)
            paths[2].write_bytes(b"broken")  # 壊れた画像があっても開ける
            root = tk.Tk()
            chosen = []
            picker = ImagePicker(root, video, paths, paths[1], chosen.append)
            root.update()
            self.assertEqual(len(picker.cells), 3)
            self.assertEqual(picker.index, 1)
            picker.select(0)
            picker.apply()
            self.assertEqual(chosen, [paths[0]])
            root.destroy()


class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        patches = [mock.patch.object(settings, "videos_dir", lambda: self.dir / "Videos"),
                   mock.patch.object(settings, "settings_file", lambda: self.dir / "conf" / "settings.json")]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_defaults_and_remembered_folders(self):
        settings.ensure_default_dirs()
        root = self.dir / "Videos" / "thumb-embedder"
        self.assertEqual(sorted(p.name for p in root.iterdir()), sorted(["動画", "画像", "出力"]))
        self.assertEqual(settings.load_dirs()["video"], str(root / "動画"))
        settings.save_dirs({"video": "D:/mine", "image": "", "output": "D:/out"})
        loaded = settings.load_dirs()
        self.assertEqual((loaded["video"], loaded["image"]), ("D:/mine", str(root / "画像")))
        settings.settings_file().write_text("broken", encoding="utf-8")
        self.assertEqual(settings.load_dirs()["video"], str(root / "動画"))

    def test_window_fits_and_reset(self):
        from thumb_embedder import App

        settings.save_dirs({"video": "D:/mine", "image": "D:/mine", "output": "D:/mine"})
        app = App()
        self.addCleanup(app.destroy)
        app.update()
        self.assertEqual(app.video_dir.get(), "D:/mine")
        app.on_reset_dirs()
        self.assertEqual(app.output_dir.get(), str(settings.default_dirs()["output"]))
        # 初期の大きさでも、下の表示と右端のボタンが窓の中にある
        for widget in (app.lbl_status, app.btn_run, app.tree):
            self.assertLessEqual(widget.winfo_rooty() + widget.winfo_height(),
                                 app.winfo_rooty() + app.winfo_height())
            self.assertGreater(widget.winfo_height(), 1)

    def test_glass_controls(self):
        from thumb_embedder import App

        app = App()
        self.addCleanup(app.destroy)
        app.update()
        before = app.skip_existing.get()
        app.check_skip.invoke()
        self.assertNotEqual(app.skip_existing.get(), before)
        calls = []
        app.btn_run.command = lambda: calls.append(1)
        app.btn_run.config(state="disabled")
        app.btn_run.invoke()
        app.btn_run.config(state="normal")
        app.btn_run.invoke()
        self.assertEqual(calls, [1])
        with mock.patch("thumb_embedder.messagebox.showinfo") as info:
            app.btn_help.invoke()
        self.assertIn("照合", info.call_args.args[1])
        app.geometry("900x600")
        for _ in range(20):
            app.update()
            app.after(10)
        self.assertEqual(app._size, (app.winfo_width(), app.winfo_height()))


if __name__ == "__main__":
    unittest.main()
