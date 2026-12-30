"""照合・埋め込み・コマ切り出し(画面に依存しない処理)。"""
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

VIDEO_EXTS = {".mp4", ".m4v", ".mov"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
SPLIT_TOKEN = " - frame at "
# mov を mp4 にするとき、そのままコピーできる音声。これ以外は AAC に変換する
MP4_AUDIO = {"aac", "mp3", "ac3", "eac3", "alac"}
# Windows の exe 版で ffmpeg の黒い画面が出ないようにする
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
LOG_FIELDS = ["video", "status", "image", "result", "attached_pic", "output"]
# Excel が数式とみなす先頭文字
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def find_tool(name: str) -> str | None:
    """配布版は同梱の exe を使い、なければ PATH から探す。"""
    if getattr(sys, "frozen", False):
        bundled = Path(sys._MEIPASS) / f"{name}.exe"
        if bundled.is_file():
            return str(bundled)
    return shutil.which(name)


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        stdin=subprocess.DEVNULL, creationflags=NO_WINDOW,
    )


def error_tail(proc: subprocess.CompletedProcess) -> str:
    lines = (proc.stderr or "").strip().splitlines()
    return lines[-1] if lines else "ffmpeg failed"


def match_images(video_dir: Path, image_dir: Path) -> list[dict]:
    def files(folder: Path, exts: set[str]) -> list[Path]:
        found = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in exts]
        return sorted(found, key=lambda p: p.name.lower())

    grouped: dict[str, list[Path]] = {}
    for img in files(image_dir, IMAGE_EXTS):
        if SPLIT_TOKEN in img.stem:
            # 動画名にも区切り文字が含まれる場合があるので、最後の区切りで分ける
            grouped.setdefault(img.stem.rsplit(SPLIT_TOKEN, 1)[0], []).append(img)

    rows = []
    for vid in files(video_dir, VIDEO_EXTS):
        candidates = list(grouped.get(vid.stem, []))
        status = "OK" if len(candidates) == 1 else "複数件" if candidates else "0件"
        rows.append({
            "video": vid,
            "candidates": candidates,
            "selected": candidates[0] if candidates else None,
            "status": status,
            "result": "",
            "attached_pic": "",
        })
    return rows


def output_names(videos: list[Path]) -> dict[Path, str]:
    """動画ごとの出力ファイル名。mov は mp4 にし、名前がぶつからないようにする。"""
    names: dict[Path, str] = {}
    used = {v.name.lower() for v in videos if v.suffix.lower() != ".mov"}
    for v in videos:
        if v.suffix.lower() != ".mov":
            names[v] = v.name
            continue
        name = f"{v.stem}.mp4"
        n = 1
        while name.lower() in used:
            name = f"{v.stem}_mov{'' if n == 1 else n}.mp4"
            n += 1
        used.add(name.lower())
        names[v] = name
    return names


def same_path(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:  # 片方がまだ存在しない
        return os.path.normcase(a.resolve()) == os.path.normcase(b.resolve())


def probe(ffprobe: str, path: Path) -> dict:
    proc = run([ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    if proc.returncode != 0:
        raise RuntimeError(error_tail(proc))
    return json.loads(proc.stdout or "{}")


def is_cover(stream: dict) -> bool:
    return int(stream.get("disposition", {}).get("attached_pic", 0)) == 1


def check_attached_pic(ffprobe: str, path: Path) -> str:
    try:
        streams = probe(ffprobe, path).get("streams", [])
    except (OSError, RuntimeError, ValueError):
        return "確認失敗"
    return "あり" if any(is_cover(s) for s in streams) else "なし"


def _temp_file(folder: Path | None, suffix: str) -> Path:
    fd, name = tempfile.mkstemp(suffix=suffix, dir=str(folder) if folder else None)
    os.close(fd)
    return Path(name)


def _as_cover_image(image: Path) -> tuple[Path, bool]:
    """mp4 のサムネイルにできる形式(JPEG/PNG)にする。戻り値は(パス, 一時ファイルか)。"""
    with Image.open(image) as im:
        if im.format in ("JPEG", "PNG"):
            return image, False
        tmp = _temp_file(None, ".jpg")
        im.convert("RGB").save(tmp, "JPEG", quality=95)
        return tmp, True


def build_command(ffmpeg: str, info: dict, video: Path, cover: Path, out: Path) -> list[str]:
    streams = info.get("streams", [])
    pictures = [s for s in streams if s.get("codec_type") == "video"]
    cmd = [ffmpeg, "-nostdin", "-y", "-i", str(video), "-i", str(cover)]

    if video.suffix.lower() == ".mov":
        # mov 特有のデータトラックは mp4 に入らないため、映像と音声だけを移す
        cmd += ["-map", "0:V", "-map", "0:a?"]
        kept = sum(1 for s in pictures if not is_cover(s))
    else:
        cmd += ["-map", "0"]
        for s in pictures:
            if is_cover(s):  # 古いサムネイルは外して差し替える
                cmd += ["-map", f"-0:{s['index']}"]
        kept = sum(1 for s in pictures if not is_cover(s))

    cmd += ["-map", "1:v:0", "-c", "copy"]
    if video.suffix.lower() == ".mov":
        audios = [s for s in streams if s.get("codec_type") == "audio"]
        for i, s in enumerate(audios):
            if s.get("codec_name") not in MP4_AUDIO:
                cmd += [f"-c:a:{i}", "aac", f"-b:a:{i}", "192k"]
    cmd += [f"-disposition:v:{kept}", "attached_pic", str(out)]
    return cmd


def embed_thumbnail(ffmpeg: str, ffprobe: str, video: Path, image: Path, out: Path) -> tuple[bool, str]:
    if same_path(video, out):
        return False, "出力先が元動画と同じため中止"
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = cover = None
    is_temp_cover = False
    try:
        info = probe(ffprobe, video)
        cover, is_temp_cover = _as_cover_image(image)
        tmp = _temp_file(out.parent, out.suffix)
        proc = run(build_command(ffmpeg, info, video, cover, tmp))
        if proc.returncode != 0 or tmp.stat().st_size == 0:
            return False, error_tail(proc)
        tmp.replace(out)
        return True, "OK"
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)
        if is_temp_cover:
            cover.unlink(missing_ok=True)


def video_info(ffprobe: str, path: Path) -> dict:
    """再生画面に必要な情報(表示サイズ・長さ・1コマの秒数・開始時刻)。"""
    data = probe(ffprobe, path)
    stream = next(
        (s for s in data.get("streams", []) if s.get("codec_type") == "video" and not is_cover(s)), None
    )
    if stream is None:
        raise RuntimeError("映像がありません")

    def ratio(text: str | None, default: float) -> float:
        try:
            a, b = str(text).replace(":", "/").split("/")
            return float(a) / float(b) if float(a) and float(b) else default
        except (ValueError, ZeroDivisionError):
            return default

    width = stream["width"] * ratio(stream.get("sample_aspect_ratio"), 1.0)
    height = stream["height"]
    rotation = next((d["rotation"] for d in stream.get("side_data_list", []) if "rotation" in d), 0)
    if round(float(rotation)) % 180:
        width, height = height, width
    fmt = data.get("format", {})
    return {
        "width": int(round(width)),
        "height": int(height),
        "duration": float(fmt.get("duration") or stream.get("duration") or 0),
        "start": float(fmt.get("start_time") or 0),
        "frame": 1 / ratio(stream.get("avg_frame_rate"), 30.0),
    }


def extract_frame(ffmpeg: str, video: Path, seconds: float, frame: float, out: Path) -> None:
    """先頭から seconds 秒の位置にあるコマを画像として保存する。"""
    # -ss は指定時刻以降の最初のコマを返すので、わずかに手前を指定する
    position = max(0.0, seconds - frame * 0.25)
    out.unlink(missing_ok=True)
    proc = run([
        ffmpeg, "-nostdin", "-y", "-ss", f"{position:.4f}", "-i", str(video), "-map", "0:V:0",
        "-vf", "scale='trunc(iw*if(gt(sar,0),sar,1))':ih,setsar=1",
        "-frames:v", "1", "-q:v", "2", "-update", "1", str(out),
    ])
    if proc.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        out.unlink(missing_ok=True)
        raise RuntimeError(error_tail(proc))


def capture_path(image_dir: Path, video: Path, seconds: float) -> Path:
    ms = int(round(seconds * 1000))
    base = f"{video.stem}{SPLIT_TOKEN}{ms // 60000}m{ms // 1000 % 60:02d}s{ms % 1000:03d}"
    path = image_dir / f"{base}.jpg"
    n = 2
    while path.exists():  # 既存の画像は上書きしない
        path = image_dir / f"{base}_{n}.jpg"
        n += 1
    return path


def image_label(image: Path, video: Path) -> str:
    """画像選択画面の表示名。動画名と区切りを省き、時刻などの部分だけにする。"""
    prefix = f"{video.stem}{SPLIT_TOKEN}"
    return image.stem[len(prefix):] if image.stem.startswith(prefix) else image.name


def csv_safe(value: str) -> str:
    """ファイル名が Excel で数式として実行されないよう、先頭に ' を付ける。"""
    return f"'{value}" if value.startswith(FORMULA_PREFIXES) else value


def write_log(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=LOG_FIELDS)
        writer.writeheader()
        writer.writerows({key: csv_safe(value) for key, value in row.items()} for row in rows)
