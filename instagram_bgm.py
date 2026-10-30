"""사용자가 넣은 bgm.mp3 를 영상 소리로 섞는다. 음원 보관함은 받지 않는다."""

from __future__ import annotations

import os
import shutil
import subprocess


def apply_bgm(video_path, bgm_path):
    """원본은 video_original.mp4 로 남기고, 섞인 영상 경로를 돌려준다."""
    video_path = os.path.abspath(video_path)
    bgm_path = os.path.abspath(bgm_path)
    folder = os.path.dirname(video_path)
    original = os.path.join(folder, "video_original.mp4")
    if not os.path.isfile(original):
        shutil.copy2(video_path, original)
    mixed = os.path.join(folder, "video_bgm.mp4")
    command = [
        "ffmpeg",
        "-y",
        "-i",
        original,
        "-stream_loop",
        "-1",
        "-i",
        bgm_path,
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-shortest",
        mixed,
    ]
    try:
        done = subprocess.run(
            command,
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as error:
        raise RuntimeError("BGM을 섞려면 ffmpeg 가 필요합니다.") from error
    if done.returncode != 0 or not os.path.isfile(mixed):
        detail = (done.stderr or done.stdout or "").strip().splitlines()
        tail = detail[-1] if detail else "ffmpeg 실패"
        raise RuntimeError(f"BGM 합성 실패: {tail}")
    print(f"BGM 합성: {os.path.basename(mixed)}")
    return mixed
