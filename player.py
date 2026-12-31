"""動画を再生して、好きな場面をサムネイル画像として保存する画面。"""
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from ffpyplayer.player import MediaPlayer
from PIL import Image, ImageTk

import core
import glass

VIEW_W, VIEW_H = 854, 480
WIN_W, WIN_H = 890, 610
SCREEN = "#06222A"  # 映像の周りの余白
NOTICE_MS = 4000  # 保存の通知を出しておく時間


def clock(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    return f"{ms // 60000}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


class PlayerWindow(tk.Toplevel):
    def __init__(self, parent, ffmpeg: str, ffprobe: str, video: Path, image_dir: Path, on_capture) -> None:
        info = core.video_info(ffprobe, video)  # 失敗したら画面を作る前に呼び出し元へ
        super().__init__(parent)
        self.title(f"場面を選ぶ - {video.name}")
        self.ffmpeg, self.video, self.image_dir, self.on_capture = ffmpeg, video, image_dir, on_capture
        self.info = info
        self.position = 0.0  # 先頭からの秒数
        self.playing = True
        self.dragging = False
        self.seek_target: float | None = None
        self.seek_deadline = 0.0
        self.timer = None
        self.last_frame = time.monotonic()
        self.still_job = None
        self.notice_job = None
        self.photo = None
        self.notice_photo = None
        self.temp = tempfile.TemporaryDirectory()

        scale = min(VIEW_W / info["width"], VIEW_H / info["height"], 1.0)
        self.size = (max(2, int(info["width"] * scale)), max(2, int(info["height"] * scale)))

        self._build_ui()
        self.player = MediaPlayer(str(video), ff_opts={"out_fmt": "rgb24"})
        self.player.set_size(*self.size)
        self.player.set_volume(0.8)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.transient(parent)
        self.grab_set()
        self.focus_set()
        self._tick()

    def _build_ui(self) -> None:
        """映像と操作部を、それぞれガラス板に載せる。"""
        self.resizable(False, False)
        self.configure(bg=glass.DEEP)
        back = glass.background(WIN_W, WIN_H, [(10, 10, 870, 496), (10, 516, 870, 84)], [])
        self.back_photo = ImageTk.PhotoImage(back)
        backdrop = tk.Canvas(self, width=WIN_W, height=WIN_H, highlightthickness=0, bd=0)
        backdrop.create_image(0, 0, image=self.back_photo, anchor="nw")
        backdrop.pack()

        self.canvas = tk.Canvas(self, bg=SCREEN, highlightthickness=0)
        self.canvas.place(x=18, y=18, width=VIEW_W, height=VIEW_H)

        # 保存の通知。キャンバスは描き直すので、上に重ねる別の部品にする
        self.notice = tk.Label(self, bg="#EEF2F0", fg=glass.MIDNIGHT, justify="left", compound="left",
                               font=glass.FONT, padx=10, pady=8, wraplength=300, highlightthickness=1,
                               highlightbackground="#FFFFFF")

        self.seekbar = glass.Slider(self, from_=0, to=max(self.info["duration"], 0.001))
        self.seekbar.place_on(back, 22, 524, 846, 18)
        self.seekbar.bind("<Button-1>", self._drag)
        self.seekbar.bind("<B1-Motion>", self._drag)
        self.seekbar.bind("<ButtonRelease-1>", self._drop)

        # 作った順が Tab キーの移動順になる
        self.btn_play = glass.Button(self, "", self.toggle, icon_name="pause", diameter=44)
        self.btn_play.place_on(back, 22, 546, 48, 50)
        frame = self.info["frame"]
        steps = (("−5秒", -5), ("−1コマ", -frame), ("+1コマ", frame), ("+5秒", 5))
        for i, (label, delta) in enumerate(steps):
            glass.Button(self, label, lambda d=delta: self.step(d)).place_on(back, 82 + i * 62, 555, 58, 31)
        self.lbl_time = glass.Label(self, "")
        self.lbl_time.place_on(back, 342, 558, 164, 26)
        self.btn_capture = glass.Button(self, "この場面をサムネイルにする", self.capture, light=True, font=glass.FONT)
        self.btn_capture.place_on(back, 650, 549, 220, 43)
        glass.Label(self, "音量", glass.FONT_SMALL, glass.MIST).place_on(back, 514, 558, 30, 26)
        self.volume = glass.Slider(self, value=0.8, command=lambda v: self.player.set_volume(v))
        self.volume.place_on(back, 548, 562, 90, 18)

        self.bind("<space>", lambda _e: self.toggle())
        self.bind("<Left>", lambda _e: self.step(-self.info["frame"]))
        self.bind("<Right>", lambda _e: self.step(self.info["frame"]))

    def _show(self, image: Image.Image) -> None:
        self.photo = ImageTk.PhotoImage(image)
        self.canvas.delete("all")
        self.canvas.create_image(VIEW_W // 2, VIEW_H // 2, image=self.photo)

    def _update_time(self) -> None:
        self.lbl_time.config(text=f"{clock(self.position)} / {clock(self.info['duration'])}")
        if not self.dragging:
            self.seekbar.set(self.position)

    def _tick(self) -> None:
        self.timer = None
        if not self.playing:
            return
        frame, value = self.player.get_frame()
        delay = 10
        # 末尾では終了の合図が来ないことがあるので、新しいコマが途切れたかも見る
        near_end = self.position >= self.info["duration"] - 0.5
        if value == "eof" or (frame is None and near_end and time.monotonic() - self.last_frame > 0.7):
            self._set_playing(False)
            self.player.set_pause(True)
            return
        if frame is not None:
            picture, pts = frame
            self.last_frame = time.monotonic()
            position = max(0.0, pts - self.info["start"])
            # シーク直後に残っている古いコマは表示しない
            stale = (self.seek_target is not None and abs(position - self.seek_target) > 1.0
                     and time.monotonic() < self.seek_deadline)
            if not stale:
                self.seek_target = None
                self.position = position
                data = bytes(picture.to_bytearray()[0])
                self._show(Image.frombytes("RGB", picture.get_size(), data))
                self._update_time()
            if isinstance(value, float):
                delay = max(1, int(value * 1000))
        self.timer = self.after(delay, self._tick)

    def _set_playing(self, playing: bool) -> None:
        self.playing = playing
        self.btn_play.config(icon_name="pause" if playing else "play")
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None

    def toggle(self) -> None:
        if self.playing:
            self._set_playing(False)
            self.player.set_pause(True)
            self._queue_still()
            return
        if self.position >= self.info["duration"] - 2 * self.info["frame"]:
            self.position = 0.0
        self._seek_player(self.position)
        self.player.set_pause(False)
        self.last_frame = time.monotonic()
        self._set_playing(True)
        self._tick()

    def _seek_player(self, position: float) -> None:
        self.seek_target = position
        self.last_frame = time.monotonic()
        self.seek_deadline = time.monotonic() + 2.0
        self.player.seek(position + self.info["start"], relative=False, accurate=True)

    def _clamp(self, position: float) -> float:
        return max(0.0, min(position, self.info["duration"] - self.info["frame"]))

    def step(self, delta: float) -> None:
        if self.playing and abs(delta) >= 1:  # 再生中の ±5秒 は再生を続ける
            self.position = self._clamp(self.position + delta)
            self._seek_player(self.position)
            return
        if self.playing:
            self._set_playing(False)
            self.player.set_pause(True)
        self.position = self._clamp(self.position + delta)
        self._update_time()
        self._queue_still()

    def _drag(self, event) -> str:
        self.dragging = True
        self.seekbar.set(self.seekbar.value_at(event.x))
        return "break"

    def _drop(self, _event) -> str:
        self.dragging = False
        self.position = self._clamp(float(self.seekbar.get()))
        if self.playing:
            self._seek_player(self.position)
        else:
            self._update_time()
            self._queue_still()
        return "break"

    def _queue_still(self) -> None:
        # 矢印キーの連打で ffmpeg が何度も動かないよう、少し待ってから切り出す
        if self.still_job:
            self.after_cancel(self.still_job)
        self.still_job = self.after(120, self._show_still)

    def _show_still(self) -> None:
        """停止中の表示。保存される画像と同じ方法で切り出す。"""
        self.still_job = None
        if self.playing:
            return
        path = Path(self.temp.name) / "still.jpg"
        try:
            core.extract_frame(self.ffmpeg, self.video, self.position, self.info["frame"], path)
            with Image.open(path) as im:
                self._show(im.resize(self.size))
        except (OSError, RuntimeError) as e:
            self.lbl_time.config(text=f"表示できません: {e}")

    def capture(self) -> None:
        if self.playing:
            self.toggle()
        out = core.capture_path(self.image_dir, self.video, self.position)
        try:
            core.extract_frame(self.ffmpeg, self.video, self.position, self.info["frame"], out)
        except (OSError, RuntimeError) as e:
            messagebox.showerror("保存できません", str(e), parent=self)
            return
        self.on_capture(out)
        self._show_notice(out)

    def _show_notice(self, saved: Path) -> None:
        if self.notice_job:
            self.after_cancel(self.notice_job)
        try:
            with Image.open(saved) as im:
                im.thumbnail((96, 72))
                self.notice_photo = ImageTk.PhotoImage(im)
        except OSError:  # 小さな画像が作れなくても文字は出す
            self.notice_photo = None
        self.notice.config(
            image=self.notice_photo or "",
            text=f"  ✓ サムネイルを保存しました\n  {saved.name}\n  この動画の画像に設定しました",
        )
        self.notice.place(in_=self.canvas, relx=1.0, x=-10, y=10, anchor="ne")
        self.notice.lift()
        self.notice_job = self.after(NOTICE_MS, self._hide_notice)

    def _hide_notice(self) -> None:
        self.notice_job = None
        self.notice.place_forget()

    def destroy(self) -> None:
        for job in (self.timer, self.still_job, self.notice_job):
            if job:
                self.after_cancel(job)
        self.timer = self.still_job = self.notice_job = None
        self.playing = False
        if getattr(self, "player", None):
            self.player.close_player()
            self.player = None
        self.temp.cleanup()
        super().destroy()
