"""PyInstaller で exe を作る。ffpyplayer の DLL を一緒に入れる。"""
from pathlib import Path

import ffpyplayer
import PyInstaller.__main__

args = ["thumb_embedder.py", "--onefile", "--windowed", "--name", "thumb-embedder"]
for folder in ffpyplayer.dep_bins:
    for dll in Path(folder).glob("*.dll"):
        args += ["--add-binary", f"{dll}{';'}."]
PyInstaller.__main__.run(args)
