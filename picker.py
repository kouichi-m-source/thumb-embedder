"""候補の画像を見比べて、埋め込む1枚を選ぶ画面。"""
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from PIL import Image, ImageTk

import core
import glass

THUMB = (200, 130)
COLUMNS = 3
CELL = "#16484E"


class ImagePicker(tk.Toplevel):
    def __init__(self, parent, video: Path, candidates: list[Path], selected: Path | None, on_choose) -> None:
        super().__init__(parent)
        self.title(f"画像を選択 - {video.name}")
        self.candidates, self.on_choose = list(candidates), on_choose
        self.index = self.candidates.index(selected) if selected in self.candidates else 0
        self.photos: list[ImageTk.PhotoImage] = []
        self.cells: list[tk.Frame] = []
        self.transient(parent)

        glass.style_widgets(self)
        self.configure(bg=glass.DEEP)
        self.backdrop = tk.Canvas(self, highlightthickness=0, bd=0, bg=glass.DEEP)
        self.backdrop.place(x=0, y=0, relwidth=1, relheight=1)
        self.lbl_guide = glass.Label(self, "埋め込む画像を選んでください(ダブルクリックで決定):")

        self.body = tk.Frame(self, bg=glass.FIELD)
        self.canvas = tk.Canvas(self.body, highlightthickness=0, bg=glass.FIELD)
        bar = ttk.Scrollbar(self.body, orient="vertical", command=self.canvas.yview,
                            style="Glass.Vertical.TScrollbar")
        self.canvas.configure(yscrollcommand=bar.set)
        if len(self.candidates) > COLUMNS * 2:  # 2段に収まるときはスクロールバーを出さない
            bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.grid_frame = tk.Frame(self.canvas, bg=glass.FIELD)
        self.canvas.create_window(0, 0, window=self.grid_frame, anchor="nw")
        for i, path in enumerate(self.candidates):
            self._add_cell(i, path, core.image_label(path, video))
        self.btn_apply = glass.Button(self, "決定", self.apply, light=True, font=glass.FONT)

        self.grid_frame.update_idletasks()
        width = self.grid_frame.winfo_reqwidth()
        height = self.grid_frame.winfo_reqheight()
        self.canvas.configure(scrollregion=(0, 0, width, height))
        rows = (len(self.candidates) + COLUMNS - 1) // COLUMNS
        # 1〜2枚でも説明文が切れない幅にし、多いときは2段ぶんの高さで縦スクロールする
        view_w = max(width, 420)
        view_h = height if rows <= 2 else height * 2 // rows
        win_w, win_h = view_w + 10 + 40, view_h + 123
        self.geometry(f"{win_w}x{win_h}")
        self.minsize(win_w, win_h)
        self._size = None
        self._layout(win_w, win_h)

        self.bind("<Configure>", self._on_resize)
        self.bind("<MouseWheel>", self._wheel)
        self.bind("<Return>", lambda _e: self.apply())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.select(self.index)
        self.canvas.yview_moveto((self.index // COLUMNS) / max(1, rows))
        self.grab_set()
        self.focus_set()

    def _on_resize(self, event) -> None:
        if event.widget is self and (event.width, event.height) != self._size:
            self._layout(event.width, event.height)

    def _layout(self, width: int, height: int) -> None:
        self._size = (width, height)
        panel = (12, 42, width - 24, height - 107)
        back = glass.background(width, height, [panel], [])
        self._back_photo = ImageTk.PhotoImage(back)
        self.backdrop.delete("all")
        self.backdrop.create_image(0, 0, image=self._back_photo, anchor="nw")
        self.lbl_guide.place_on(back, 16, 10, width - 32, 24)
        self.body.place(x=20, y=50, width=width - 40, height=height - 123)
        self.btn_apply.place_on(back, width // 2 - 60, height - 55, 120, 43)

    def _add_cell(self, i: int, path: Path, label: str) -> None:
        cell = tk.Frame(self.grid_frame, highlightthickness=3, cursor="hand2", bg=CELL)
        cell.grid(row=i // COLUMNS, column=i % COLUMNS, padx=4, pady=4, sticky="n")
        box = tk.Frame(cell, width=THUMB[0], height=THUMB[1], bg=CELL)
        box.pack_propagate(False)
        box.pack(padx=4, pady=4)
        try:
            with Image.open(path) as im:
                im.thumbnail(THUMB)
                self.photos.append(ImageTk.PhotoImage(im))
            picture = tk.Label(box, image=self.photos[-1], bd=0, bg=CELL)
        except (OSError, ValueError, Image.DecompressionBombError):
            picture = tk.Label(box, text="読み込めません", bg=CELL, fg=glass.CORAL, font=glass.FONT)
        picture.pack(expand=True)
        name = tk.Label(cell, text=label, wraplength=THUMB[0], justify="center", bg=CELL, fg=glass.MILK,
                        font=glass.FONT)
        name.pack(pady=(0, 4))
        for widget in (cell, box, picture, name):
            widget.bind("<Button-1>", lambda _e, n=i: self.select(n))
            widget.bind("<Double-Button-1>", lambda _e, n=i: (self.select(n), self.apply()))
        self.cells.append(cell)

    def _wheel(self, event) -> None:
        if self.canvas.yview() != (0.0, 1.0):
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    def select(self, index: int) -> None:
        self.index = index
        for i, cell in enumerate(self.cells):
            chosen = i == index
            face = glass.MIST if chosen else CELL
            box, name = cell.winfo_children()
            cell.config(bg=face, highlightbackground="#FFFFFF" if chosen else glass.FIELD,
                        highlightcolor="#FFFFFF" if chosen else glass.FIELD)
            box.config(bg=face)
            box.winfo_children()[0].config(bg=face)
            name.config(bg=face, fg=glass.MIDNIGHT if chosen else glass.MILK)

    def apply(self) -> None:
        self.on_choose(self.candidates[self.index])
        self.destroy()
