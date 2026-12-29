import csv
import datetime
import sys
import threading
import tkinter as tk
import traceback
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from core import check_attached_pic, embed_thumbnail, find_tool, match_images, output_names, same_path
from player import PlayerWindow

ERROR_LOG = Path.home() / "thumb_embedder_error.log"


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

    def report_callback_exception(self, exc, value, tb) -> None:
        # exe / pythonw ではエラーが画面に出ないので、ファイルに残して知らせる
        with ERROR_LOG.open("a", encoding="utf-8") as f:
            traceback.print_exception(exc, value, tb, file=f)
        messagebox.showerror("エラー", f"{value}\n\n詳細: {ERROR_LOG}")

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
        ttk.Button(frm_opts, text="再生して場面を選ぶ", command=self.on_play).pack(side="left", padx=6)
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
        self.tree.bind("<Double-1>", self._on_double_click)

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
            with log_path.open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(
                    f, fieldnames=["video", "status", "image", "result", "attached_pic", "output"]
                )
                writer.writeheader()
                writer.writerows(log_rows)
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
    if "--selftest" in sys.argv:  # ビルドした exe が単体で動くかの確認用
        from selftest import selftest

        sys.exit(selftest(ERROR_LOG))
    App().mainloop()
