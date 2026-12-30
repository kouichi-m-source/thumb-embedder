"""候補の画像を見比べて、埋め込む1枚を選ぶ画面。"""
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from PIL import Image, ImageTk

import core

THUMB = (200, 130)
COLUMNS = 3
SELECTED = "#1a73e8"


class ImagePicker(tk.Toplevel):
    def __init__(self, parent, video: Path, candidates: list[Path], selected: Path | None, on_choose) -> None:
        super().__init__(parent)
        self.title(f"画像を選択 - {video.name}")
        self.candidates, self.on_choose = list(candidates), on_choose
        self.index = self.candidates.index(selected) if selected in self.candidates else 0
        self.photos: list[ImageTk.PhotoImage] = []
        self.cells: list[tk.Frame] = []
        self.transient(parent)

        ttk.Label(self, text="埋め込む画像を選んでください(ダブルクリックで決定):").pack(anchor="w", padx=12, pady=(12, 4))
        ttk.Button(self, text="決定", command=self.apply).pack(side="bottom", pady=10)

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=12)
        self.canvas = tk.Canvas(body, highlightthickness=0)
        bar = ttk.Scrollbar(body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.grid_frame = ttk.Frame(self.canvas)
        self.canvas.create_window(0, 0, window=self.grid_frame, anchor="nw")
        for i, path in enumerate(self.candidates):
            self._add_cell(i, path, core.image_label(path, video))

        self.grid_frame.update_idletasks()
        width = self.grid_frame.winfo_reqwidth()
        height = self.grid_frame.winfo_reqheight()
        # 1〜2枚でも説明文が切れない幅にし、多いときは2段ぶんの高さで縦スクロールする
        self.canvas.configure(width=max(width, 420), scrollregion=(0, 0, width, height))
        rows = (len(self.candidates) + COLUMNS - 1) // COLUMNS
        self.canvas.configure(height=height if rows <= 2 else height * 2 // rows)

        self.bind("<MouseWheel>", self._wheel)
        self.bind("<Return>", lambda _e: self.apply())
        self.bind("<Escape>", lambda _e: self.destroy())
        self.select(self.index)
        self.canvas.yview_moveto((self.index // COLUMNS) / max(1, rows))
        self.grab_set()
        self.focus_set()

    def _add_cell(self, i: int, path: Path, label: str) -> None:
        cell = tk.Frame(self.grid_frame, highlightthickness=3, cursor="hand2")
        cell.grid(row=i // COLUMNS, column=i % COLUMNS, padx=4, pady=4, sticky="n")
        box = tk.Frame(cell, width=THUMB[0], height=THUMB[1])
        box.pack_propagate(False)
        box.pack(padx=4, pady=4)
        try:
            with Image.open(path) as im:
                im.thumbnail(THUMB)
                self.photos.append(ImageTk.PhotoImage(im))
            picture = ttk.Label(box, image=self.photos[-1])
        except (OSError, ValueError, Image.DecompressionBombError):
            picture = ttk.Label(box, text="読み込めません")
        picture.pack(expand=True)
        name = ttk.Label(cell, text=label, wraplength=THUMB[0], justify="center")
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
        base = self.cget("background")
        for i, cell in enumerate(self.cells):
            color = SELECTED if i == index else base
            cell.config(highlightbackground=color, highlightcolor=color)

    def apply(self) -> None:
        self.on_choose(self.candidates[self.index])
        self.destroy()
