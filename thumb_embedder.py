import csv
import datetime
import json
import os
import shutil
import subprocess
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

VIDEO_EXTS = {".mp4", ".m4v", ".mov"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
SPLIT_TOKEN = " - frame at "


def find_tool(name: str) -> str | None:
    return shutil.which(name)


def match_images(video_dir: Path, image_dir: Path) -> list[dict]:
    videos = sorted(
        [p for p in video_dir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS],
        key=lambda p: p.name.lower(),
    )
    images = sorted(
        [p for p in image_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS],
        key=lambda p: p.name.lower(),
    )

    # 画像名を「 - frame at 」で分割し、左側（動画の拡張子なし名）でグルーピング
    grouped: dict[str, list[Path]] = {}
    for img in images:
        stem = img.stem
        if SPLIT_TOKEN not in stem:
            continue
        left, _right = stem.split(SPLIT_TOKEN, 1)
        grouped.setdefault(left, []).append(img)

    rows = []
    for vid in videos:
        candidates = grouped.get(vid.stem, [])
        if len(candidates) == 1:
            status = "OK"
            selected = candidates[0]
        elif len(candidates) > 1:
            status = "複数件"
            selected = candidates[0]
        else:
            status = "0件"
            selected = None

        rows.append(
            {
                "video": vid,
                "candidates": candidates,
                "selected": selected,
                "status": status,
                "result": "",
                "attached_pic": "",
            }
        )
    return rows


def embed_thumbnail(ffmpeg_path: str, video_path: Path, image_path: Path, out_path: Path) -> tuple[bool, str]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_fd, tmp_name = tempfile.mkstemp(suffix=out_path.suffix, dir=str(out_path.parent))
    os.close(tmp_fd)
    tmp_path = Path(tmp_name)

    cmd = [
        ffmpeg_path,
        "-y",
        "-i",
        str(video_path),
        "-i",
        str(image_path),
        "-map",
        "0",
        "-map",
        "1",
        "-c",
        "copy",
        "-disposition:v:1",
        "attached_pic",
        str(tmp_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not tmp_path.exists() or tmp_path.stat().st_size == 0:
        tmp_path.unlink(missing_ok=True)
        err_tail = (proc.stderr or "").strip().splitlines()[-1:] or ["ffmpeg failed"]
        return False, err_tail[0]

    tmp_path.replace(out_path)
    return True, "OK"


def check_attached_pic(ffprobe_path: str, file_path: Path) -> str:
    cmd = [
        ffprobe_path,
        "-v",
        "error",
        "-select_streams",
        "v",
        "-show_entries",
        "stream_disposition=attached_pic",
        "-of",
        "json",
        str(file_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        return "確認失敗"
    try:
        data = json.loads(proc.stdout or "{}")
        streams = data.get("streams", [])
        found = any(int(s.get("disposition", {}).get("attached_pic", 0)) == 1 for s in streams)
        return "あり" if found else "なし"
    except Exception:
        return "確認失敗"


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("MP4 サムネイル一括埋め込みツール")
        self.geometry("1020x640")

        self.video_dir = tk.StringVar()
        self.image_dir = tk.StringVar()
        self.output_dir = tk.StringVar()
        self.skip_existing = tk.BooleanVar(value=True)
        self.rows: list[dict] = []
        self.running = False

        self._build_ui()
        self._check_tools_on_start()

    def _build_ui(self) -> None:
        pad = {"padx": 8, "pady": 4}

        frm_paths = ttk.LabelFrame(self, text="フォルダ指定（元動画は変更しません）")
        frm_paths.pack(fill="x", padx=10, pady=8)

        self._add_dir_row(frm_paths, 0, "動画フォルダ", self.video_dir)
        self._add_dir_row(frm_paths, 1, "画像フォルダ", self.image_dir)
        self._add_dir_row(frm_paths, 2, "出力先フォルダ", self.output_dir)

        frm_opts = ttk.Frame(self)
        frm_opts.pack(fill="x", padx=10)

        ttk.Checkbutton(frm_opts, text="出力先に同名ファイルがあればスキップ", variable=self.skip_existing).pack(
            side="left", padx=4
        )
        ttk.Button(frm_opts, text="1. 照合して確認", command=self.on_scan).pack(side="left", padx=6)
        ttk.Button(frm_opts, text="選択行の画像を選ぶ", command=self.on_pick_image).pack(side="left", padx=6)
        self.btn_run = ttk.Button(frm_opts, text="2. 埋め込み実行", command=self.on_run)
        self.btn_run.pack(side="right", padx=6)

        cols = ("video", "status", "image", "result", "attached_pic")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=18)
        self.tree.heading("video", text="動画ファイル")
        self.tree.heading("status", text="照合")
        self.tree.heading("image", text="選択中の画像")
        self.tree.heading("result", text="処理結果")
        self.tree.heading("attached_pic", text="attached_pic")

        self.tree.column("video", width=280)
        self.tree.column("status", width=80, anchor="center")
        self.tree.column("image", width=360)
        self.tree.column("result", width=160)
        self.tree.column("attached_pic", width=100, anchor="center")
        self.tree.pack(fill="both", expand=True, padx=10, pady=8)

        frm_status = ttk.Frame(self)
        frm_status.pack(fill="x", padx=10, pady=(0, 10))

        self.progress = ttk.Progressbar(frm_status, mode="determinate")
        self.progress.pack(fill="x", pady=(0, 4))
        self.lbl_status = ttk.Label(frm_status, text="準備完了")
        self.lbl_status.pack(anchor="w")

    def _add_dir_row(self, parent: ttk.LabelFrame, row: int, label: str, var: tk.StringVar) -> None:
        ttk.Label(parent, text=label, width=14).grid(row=row, column=0, sticky="w", padx=8, pady=4)
        ttk.Entry(parent, textvariable=var).grid(row=row, column=1, sticky="ew", padx=4, pady=4)
        ttk.Button(parent, text="参照", command=lambda v=var: self._browse(v)).grid(row=row, column=2, padx=8, pady=4)
        parent.columnconfigure(1, weight=1)

    def _browse(self, var: tk.StringVar) -> None:
        selected = filedialog.askdirectory(initialdir=var.get() or str(Path.home()))
        if selected:
            var.set(selected)

    def _check_tools_on_start(self) -> None:
        missing = [t for t in ("ffmpeg", "ffprobe") if not find_tool(t)]
        if missing:
            messagebox.showwarning(
                "ツール未検出",
                f"PATH上に次が見つかりません: {', '.join(missing)}\nターミナルを再起動してからお試しください。",
            )

    def on_scan(self) -> None:
        v_dir = Path(self.video_dir.get().strip())
        i_dir = Path(self.image_dir.get().strip())
        if not v_dir.is_dir() or not i_dir.is_dir():
            messagebox.showerror("入力エラー", "動画フォルダと画像フォルダを正しく指定してください。")
            return

        self.rows = match_images(v_dir, i_dir)
        self._refresh_tree()

        ok_cnt = sum(1 for r in self.rows if r["status"] == "OK")
        multi_cnt = sum(1 for r in self.rows if r["status"] == "複数件")
        zero_cnt = sum(1 for r in self.rows if r["status"] == "0件")
        self.lbl_status.config(
            text=f"照合完了: 全{len(self.rows)}件 / OK={ok_cnt} / 複数件={multi_cnt} / 0件={zero_cnt}"
        )

    def _refresh_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for idx, r in enumerate(self.rows):
            img_name = r["selected"].name if r["selected"] else "(なし)"
            if r["status"] == "複数件":
                img_name = f"{img_name}  [候補{len(r['candidates'])}件]"
            self.tree.insert(
                "",
                "end",
                iid=str(idx),
                values=(r["video"].name, r["status"], img_name, r["result"], r["attached_pic"]),
            )

    def on_pick_image(self) -> None:
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("案内", "一覧から行を1つ選択してください。")
            return
        idx = int(sel[0])
        row = self.rows[idx]
        if not row["candidates"]:
            messagebox.showinfo("候補なし", "この動画に一致する画像がありません。")
            return

        win = tk.Toplevel(self)
        win.title(f"画像を選択 - {row['video'].name}")
        win.geometry("560x220")
        win.transient(self)
        win.grab_set()

        ttk.Label(win, text="埋め込む画像を選んでください:").pack(anchor="w", padx=12, pady=(12, 4))
        names = [p.name for p in row["candidates"]]
        cb = ttk.Combobox(win, values=names, state="readonly", width=70)
        cb.set(row["selected"].name if row["selected"] else names[0])
        cb.pack(padx=12, pady=6)

        def apply_choice() -> None:
            chosen_name = cb.get()
            for p in row["candidates"]:
                if p.name == chosen_name:
                    row["selected"] = p
                    row["status"] = "OK（手動選択）"
                    break
            self._refresh_tree()
            win.destroy()

        ttk.Button(win, text="決定", command=apply_choice).pack(pady=12)

    def on_run(self) -> None:
        if self.running:
            return
        if not self.rows:
            messagebox.showinfo("案内", "先に「1. 照合して確認」を押してください。")
            return
        out_str = self.output_dir.get().strip()
        if not out_str:
            messagebox.showerror("入力エラー", "出力先フォルダを指定してください。")
            return

        ffmpeg_path = find_tool("ffmpeg")
        ffprobe_path = find_tool("ffprobe")
        if not ffmpeg_path or not ffprobe_path:
            messagebox.showerror("エラー", "ffmpeg または ffprobe が見つかりません。")
            return

        out_dir = Path(out_str)
        skip_existing = self.skip_existing.get()
        self.running = True
        self.btn_run.config(state="disabled")
        self.progress.config(maximum=len(self.rows), value=0)

        threading.Thread(
            target=self._worker,
            args=(out_dir, skip_existing, ffmpeg_path, ffprobe_path),
            daemon=True,
        ).start()

    def _worker(self, out_dir: Path, skip_existing: bool, ffmpeg_path: str, ffprobe_path: str) -> None:
        out_dir.mkdir(parents=True, exist_ok=True)
        log_rows = []

        for idx, r in enumerate(self.rows, start=1):
            vid: Path = r["video"]
            img: Path | None = r["selected"]
            out_path = out_dir / vid.name

            if r["status"] == "0件" or img is None:
                r["result"] = "スキップ（画像0件）"
                r["attached_pic"] = "-"
            elif skip_existing and out_path.exists():
                r["result"] = "スキップ（既存）"
                r["attached_pic"] = check_attached_pic(ffprobe_path, out_path)
            else:
                ok, msg = embed_thumbnail(ffmpeg_path, vid, img, out_path)
                if ok:
                    r["result"] = "完了"
                    r["attached_pic"] = check_attached_pic(ffprobe_path, out_path)
                else:
                    r["result"] = f"失敗: {msg}"
                    r["attached_pic"] = "確認失敗"

            log_rows.append(
                {
                    "video": vid.name,
                    "status": r["status"],
                    "image": img.name if img else "",
                    "result": r["result"],
                    "attached_pic": r["attached_pic"],
                    "output": str(out_path),
                }
            )
            self.after(0, self._on_progress, idx, f"処理中 ({idx}/{len(self.rows)}): {vid.name}")

        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        log_path = out_dir / f"embed_log_{ts}.csv"
        with log_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(
                f, fieldnames=["video", "status", "image", "result", "attached_pic", "output"]
            )
            writer.writeheader()
            writer.writerows(log_rows)

        self.after(0, self._on_done, log_path)

    def _on_progress(self, value: int, text: str) -> None:
        self.progress.config(value=value)
        self.lbl_status.config(text=text)
        self._refresh_tree()

    def _on_done(self, log_path: Path) -> None:
        self.running = False
        self.btn_run.config(state="normal")
        self._refresh_tree()
        self.lbl_status.config(text=f"完了 — ログ保存: {log_path.name}")
        messagebox.showinfo("完了", f"処理が終わりました。\nログ: {log_path}")


if __name__ == "__main__":
    App().mainloop()