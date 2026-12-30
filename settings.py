"""規定のフォルダと、前回選んだフォルダの記憶。"""
import ctypes
import json
import os
import sys
import uuid
from pathlib import Path

APP_NAME = "thumb-embedder"
# 画面の欄の名前 -> 規定のフォルダ名
FOLDERS = {"video": "動画", "image": "画像", "output": "出力"}


def videos_dir() -> Path:
    """Windows の「ビデオ」。場所を移している場合も正しい場所を返す。"""
    if sys.platform == "win32":
        folder_id = (ctypes.c_byte * 16).from_buffer_copy(
            uuid.UUID("18989B1D-99B5-455B-841C-AB7C74E4DDFC").bytes_le)
        found = ctypes.c_wchar_p()
        result = ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(found))
        try:
            if result == 0:
                return Path(found.value)
        finally:
            ctypes.windll.ole32.CoTaskMemFree(found)
    return Path.home() / "Videos"


def settings_file() -> Path:
    base = os.environ.get("APPDATA")
    return (Path(base) if base else Path.home() / ".config") / APP_NAME / "settings.json"


def default_dirs() -> dict[str, Path]:
    root = videos_dir() / APP_NAME
    return {key: root / name for key, name in FOLDERS.items()}


def ensure_default_dirs() -> None:
    for folder in default_dirs().values():
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:  # 作れなくても起動はする(参照で選び直せる)
            pass


def load_dirs() -> dict[str, str]:
    """前回のフォルダ。記録がない欄は規定の場所。"""
    try:
        saved = json.loads(settings_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    result = {}
    for key, default in default_dirs().items():
        value = saved.get(key)
        result[key] = value if isinstance(value, str) and value.strip() else str(default)
    return result


def save_dirs(dirs: dict[str, str]) -> None:
    path = settings_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(dirs, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:  # 記憶できなくても作業は続けられる
        pass
