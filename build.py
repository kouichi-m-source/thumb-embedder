"""PyInstaller で配布フォルダを作る。ffpyplayer の DLL と ffmpeg/ffprobe を一緒に入れる。"""
from pathlib import Path

import ffpyplayer
import PyInstaller.__main__

# DLL を利用者が差し替えられるよう、1ファイルにまとめない
args = ["thumb_embedder.py", "--onedir", "--windowed", "--noconfirm", "--name", "thumb-embedder",
        "--hidden-import", "selftest"]
for folder in ffpyplayer.dep_bins:
    for file in Path(folder).iterdir():
        if file.suffix.lower() == ".dll" or file.name.lower() in ("ffmpeg.exe", "ffprobe.exe"):
            args += ["--add-binary", f"{file}{';'}."]
PyInstaller.__main__.run(args)
