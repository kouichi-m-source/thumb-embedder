import datetime
import os
import subprocess
import sys
import threading
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from core import (check_attached_pic, embed_thumbnail, find_tool, match_images, output_names, same_path,
                  write_log)
from picker import ImagePicker
from player import PlayerWindow
import settings

ERROR_LOG = Path.home() / "thumb_embedder_error.log"
# exe では展開先、ソースから動かすときは assets フォルダにある
ICON = Path(sys._MEIPASS) / "icon.ico" if getattr(sys, "frozen", False) else Path(__file__).parent / "assets" / "icon.ico"


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("MP4 サムネイル一括埋め込みツール")
        if sys.platform == "win32" and ICON.is_file():
            self.iconbitmap(default=str(ICON))  # 再生画面などの子画面にも使われる
        self.geometry("720x450")
        self.minsize(720, 450)

        self.video_dir = tk.StringVar()
        self.image_dir = tk.StringVar()
        self.output_dir = tk.StringVar()
        self.skip_existing = tk.BooleanVar(value=True)
        self.rows: list[dict] = []
        self.running = False

        self._build_ui()
        settings.ensure_default_dirs()
        self._set_dirs(settings.load_dirs())
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._check_tools_on_start()

    def _dir_vars(self) -> dict[str, tk.StringVar]:
        return {"video": self.video_dir, "image": self.image_dir, "output": self.output_dir}

    def _set_dirs(self, dirs: dict) -> None:
        for key, var in self._dir_vars().items():
            var.set(str(dirs[key]))

    def _save_dirs(self) -> None:
        settings.save_dirs({key: var.get().strip() for key, var in self._dir_vars().items()})

    def on_reset_dirs(self) -> None:
        if self.running:
            return
        settings.ensure_default_dirs()
        self._set_dirs(settings.default_dirs())
        self._save_dirs()

    def on_close(self) -> None:
        self._save_dirs()
        self.destroy()

    def open_folder(self, var: tk.StringVar) -> None:
        text = var.get().strip()
        # フォルダだけを開く(ファイル名が入っていても実行しない)
        if not text or not Path(text).is_dir():
            messagebox.showinfo("案内", "開けるフォルダがありません。参照で選んでください。")
            return
        try:
            if sys.platform == "win32":
                os.startfile(os.path.abspath(text))
            else:
                subprocess.Popen(["xdg-open", os.path.abspath(text)])
        except OSError as e:
            messagebox.showerror("開けません", str(e))

    def report_callback_exception(self, exc, value, tb) -> None:
        # exe / pythonw ではエラーが画面に出ないので、ファイルに残して知らせる
        with ERROR_LOG.open("a", encoding="utf-8") as f:
            traceback.print_exception(exc, value, tb, file=f)
        messagebox.showerror("エラー", f"{value}\n\n詳細: {ERROR_LOG}")

    def _build_ui(self) -> None:
        pad = {"padx": 8, "pady": 4}

        frm_paths = ttk.LabelFrame(self, text="フォルダ指定（元動画は変更しません）")
        frm_paths.pack(fill="x", padx=10, pady=(6, 4))

        self._add_dir_row(frm_paths, 0, "動画フォルダ", self.video_dir)
        self._add_dir_row(frm_paths, 1, "画像フォルダ", self.image_dir)
        self._add_dir_row(frm_paths, 2, "出力先フォルダ", self.output_dir)

        frm_opts = ttk.Frame(self)
        frm_opts.pack(fill="x", padx=10)
        ttk.Checkbutton(frm_opts, text="出力先に同名ファイルがあればスキップ", variable=self.skip_existing).pack(
            side="left", padx=4
        )
        ttk.Button(frm_opts, text="規定に戻す", command=self.on_reset_dirs).pack(side="right", padx=6)

        frm_actions = ttk.Frame(self)
        frm_actions.pack(fill="x", padx=10, pady=(4, 0))
        ttk.Button(frm_actions, text="1. 照合して確認", command=self.on_scan).pack(side="left", padx=4)
        ttk.Button(frm_actions, text="選択行の画像を選ぶ", command=self.on_pick_image).pack(side="left", padx=4)
        ttk.Button(frm_actions, text="再生して場面を選ぶ", command=self.on_play).pack(side="left", padx=4)
        self.btn_run = ttk.Button(frm_actions, text="2. 埋め込み実行", command=self.on_run)
        self.btn_run.pack(side="right", padx=6)

        # 窓を小さくしても隠れないよう、下の表示を一覧より先に配置する
        frm_status = ttk.Frame(self)
        frm_status.pack(side="bottom", fill="x", padx=10, pady=(0, 8))
        self.progress = ttk.Progressbar(frm_status, mode="determinate")
        self.progress.pack(fill="x", pady=(0, 4))
        self.lbl_status = ttk.Label(frm_status, text="準備完了")
        self.lbl_status.pack(anchor="w")

        frm_tree = ttk.Frame(self)
        frm_tree.pack(fill="both", expand=True, padx=10, pady=6)
        frm_tree.rowconfigure(0, weight=1)
        frm_tree.columnconfigure(0, weight=1)
        columns = (
            ("video", "動画ファイル", 210, "w"),
            ("status", "照合", 100, "center"),
            ("image", "選択中の画像", 260, "w"),
            ("result", "処理結果", 150, "w"),
            ("attached_pic", "attached_pic", 100, "center"),
        )
        self.tree = ttk.Treeview(frm_tree, columns=[c[0] for c in columns], show="headings", height=4)
        for name, heading, width, anchor in columns:
            self.tree.heading(name, text=heading)
            self.tree.column(name, width=width, minwidth=width, anchor=anchor)
        yscroll = ttk.Scrollbar(frm_tree, orient="vertical", command=self.tree.yview)
        xscroll = ttk.Scrollbar(frm_tree, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set, xscrollcommand=xscroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")
        xscroll.grid(row=1, column=0, sticky="ew")
        self.tree.bind("<Double-1>", self._on_double_click)

    def _add_dir_row(self, parent: ttk.LabelFrame, row: int, label: str, var: tk.StringVar) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", padx=(8, 4), pady=2)
        ttk.Button(parent, text="フォルダを開く", command=lambda v=var: self.open_folder(v)).grid(
            row=row, column=1, padx=4, pady=2)
        ttk.Entry(parent, textvariable=var).grid(row=row, column=2, sticky="ew", padx=4, pady=2)
        ttk.Button(parent, text="参照", command=lambda v=var: self._browse(v)).grid(row=row, column=3, padx=8, pady=2)
        parent.columnconfigure(2, weight=1)

    def _browse(self, var: tk.StringVar) -> None:
        selected = filedialog.askdirectory(initialdir=var.get() or str(Path.home()))
        if selected:
            var.set(selected)
            self._save_dirs()

    def _check_tools_on_start(self) -> None:
        missing = [t for t in ("ffmpeg", "ffprobe") if not find_tool(t)]
        if missing:
            messagebox.showwarning(
                "ツール未検出",
                f"PATH上に次が見つかりません: {', '.join(missing)}\nターミナルを再起動してからお試しください。",
            )

    def _on_double_click(self, event) -> None:
        if self.tree.identify_row(event.y):
            self.on_play()

    def on_play(self) -> None:
        if self.running:
            return
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("案内", "先に照合して、一覧から行を1つ選択してください。")
            return
        row = self.rows[int(sel[0])]
        image_dir = Path(self.image_dir.get().strip())
        ffmpeg_path, ffprobe_path = find_tool("ffmpeg"), find_tool("ffprobe")
        if not ffmpeg_path or not ffprobe_path:
            messagebox.showerror("エラー", "ffmpeg または ffprobe が見つかりません。")
            return
        if not self.image_dir.get().strip() or not image_dir.is_dir():
            messagebox.showerror("入力エラー", "画像の保存先になる画像フォルダを指定してください。")
            return

        def captured(path: Path) -> None:
            row["candidates"].append(path)
            row["selected"] = path
            row["status"] = "OK（手動選択）"
            self._refresh_tree()
            self.tree.selection_set(sel[0])

        try:
            PlayerWindow(self, ffmpeg_path, ffprobe_path, row["video"], image_dir, captured)
        except (OSError, RuntimeError) as e:
            messagebox.showerror("再生できません", str(e))

    def on_scan(self) -> None:
        if self.running:
            return
        v_dir = Path(self.video_dir.get().strip())
        i_dir = Path(self.image_dir.get().strip())
        if (not self.video_dir.get().strip() or not self.image_dir.get().strip()
                or not v_dir.is_dir() or not i_dir.is_dir()):
            messagebox.showerror("入力エラー", "動画フォルダと画像フォルダを正しく指定してください。")
            return

        self._save_dirs()
        self.rows = match_images(v_dir, i_dir)
        self._refresh_tree()

        ok_cnt = sum(1 for r in self.rows if r["status"] == "OK")
        multi_cnt = sum(1 for r in self.rows if r["status"] == "複数件")
        zero_cnt = sum(1 for r in self.rows if r["status"] == "0件")
        self.lbl_status.config(
            text=f"照合完了: 全{len(self.rows)}件 / OK={ok_cnt} / 複数件={multi_cnt} / 0件={zero_cnt}"
        )

    def _refresh_tree(self) -> None:
        selected = self.tree.selection()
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
        keep = [i for i in selected if self.tree.exists(i)]
        if keep:
            self.tree.selection_set(keep)

    def on_pick_image(self) -> None:
        if self.running:
            return
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("案内", "一覧から行を1つ選択してください。")
            return
        idx = int(sel[0])
        row = self.rows[idx]
        if not row["candidates"]:
            messagebox.showinfo("候補なし", "この動画に一致する画像がありません。")
            return

        def chosen(path: Path) -> None:
            row["selected"] = path
            row["status"] = "OK（手動選択）"
            self._refresh_tree()

        ImagePicker(self, row["video"], row["candidates"], row["selected"], chosen)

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
        if any(same_path(out_dir, r["video"].parent) for r in self.rows):
            messagebox.showerror("入力エラー", "元動画を守るため、出力先は動画フォルダと別にしてください。")
            return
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
        log_path = None
        error = ""
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
            names = output_names([r["video"] for r in self.rows])
            log_rows = []

            for idx, r in enumerate(self.rows, start=1):
                vid: Path = r["video"]
                img: Path | None = r["selected"]
                out_path = out_dir / names[vid]
                try:
                    if img is None:
                        r["result"], r["attached_pic"] = "スキップ（画像0件）", "-"
                    elif skip_existing and out_path.exists():
                        r["result"] = "スキップ（既存）"
                        r["attached_pic"] = check_attached_pic(ffprobe_path, out_path)
                    else:
                        ok, msg = embed_thumbnail(ffmpeg_path, ffprobe_path, vid, img, out_path)
                        r["result"] = "完了" if ok else f"失敗: {msg}"
                        r["attached_pic"] = check_attached_pic(ffprobe_path, out_path) if ok else "-"
                except Exception as e:  # 1件の失敗で全体を止めない
                    r["result"], r["attached_pic"] = f"失敗: {e}", "-"

                log_rows.append({
                    "video": vid.name,
                    "status": r["status"],
                    "image": img.name if img else "",
                    "result": r["result"],
                    "attached_pic": r["attached_pic"],
                    "output": str(out_path),
                })
                self.after(0, self._on_progress, idx, f"処理中 ({idx}/{len(self.rows)}): {vid.name}")

            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            log_path = out_dir / f"embed_log_{ts}.csv"
            write_log(log_path, log_rows)
        except Exception as e:
            log_path, error = None, str(e)
        finally:
            self.after(0, self._on_done, log_path, error)

    def _on_progress(self, value: int, text: str) -> None:
        self.progress.config(value=value)
        self.lbl_status.config(text=text)
        self._refresh_tree()

    def _on_done(self, log_path: Path | None, error: str) -> None:
        self.running = False
        self.btn_run.config(state="normal")
        self._refresh_tree()
        if log_path is None:
            self.lbl_status.config(text="中断しました")
            messagebox.showerror("エラー", f"処理を完了できませんでした。\n{error}")
            return
        self.lbl_status.config(text=f"完了 — ログ保存: {log_path.name}")
        messagebox.showinfo("完了", f"処理が終わりました。\nログ: {log_path}")


if __name__ == "__main__":
    if "--make-folders" in sys.argv:  # インストーラーが規定のフォルダを作るときに使う
        settings.ensure_default_dirs()
        sys.exit(0)
    if "--selftest" in sys.argv:  # ビルドした exe が単体で動くかの確認用
        from selftest import selftest

        sys.exit(selftest(ERROR_LOG))
    App().mainloop()
