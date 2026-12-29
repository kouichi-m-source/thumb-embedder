"""配布版の確認: 同梱の ffmpeg で動画を作り、コマを切り出して再生できるかを調べる。"""
import sys
import tempfile
import time
import traceback
from pathlib import Path

from ffpyplayer.player import MediaPlayer

import core


def selftest(log: Path) -> int:
    try:
        ffmpeg, ffprobe = core.find_tool("ffmpeg"), core.find_tool("ffprobe")
        if getattr(sys, "frozen", False):
            for tool in (ffmpeg, ffprobe):
                if not tool or Path(tool).parent != Path(sys._MEIPASS):
                    raise RuntimeError(f"同梱の ffmpeg が使われていません: {tool}")
        with tempfile.TemporaryDirectory() as name:
            video = Path(name) / "sample.mp4"
            made = core.run([
                ffmpeg, "-nostdin", "-f", "lavfi", "-i", "testsrc=d=3:s=320x240", "-f", "lavfi",
                "-i", "sine=d=3", "-pix_fmt", "yuv420p", "-shortest", str(video),
            ])
            if made.returncode != 0:
                raise RuntimeError(core.error_tail(made))
            info = core.video_info(ffprobe, video)
            core.extract_frame(ffmpeg, video, 1.0, info["frame"], Path(name) / "shot.jpg")
            player = MediaPlayer(str(video), ff_opts={"out_fmt": "rgb24"})
            try:
                end = time.time() + 15
                while player.get_frame()[0] is None:
                    if time.time() > end:
                        raise RuntimeError("再生できません")
                    time.sleep(0.02)
            finally:
                player.close_player()
        return 0
    except Exception:
        with log.open("a", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        return 1
