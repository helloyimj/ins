"""II 프로그램 폴더. 자료 경로는 이 파일 위치만 쓴다."""

from __future__ import annotations

import os
import shutil
import sys


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def bundle_dir():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", app_dir())
    return app_dir()


def _seed_prompts(root):
    source = os.path.join(bundle_dir(), "prompts")
    if not os.path.isdir(source):
        return
    dest = os.path.join(root, "prompts")
    for dirpath, _dirnames, filenames in os.walk(source):
        relative = os.path.relpath(dirpath, source)
        target_dir = dest if relative == "." else os.path.join(dest, relative)
        os.makedirs(target_dir, exist_ok=True)
        for name in filenames:
            src = os.path.join(dirpath, name)
            dst = os.path.join(target_dir, name)
            if not os.path.isfile(dst):
                shutil.copy2(src, dst)


def ensure_program_folder():
    root = app_dir()
    prompt = os.path.join(root, "prompts", "피드.md")
    if getattr(sys, "frozen", False):
        _seed_prompts(root)
        if not os.path.isfile(prompt):
            raise SystemExit("II 프로그램 폴더에 prompts\\피드.md 가 없습니다.")
        return root
    marker = os.path.join(root, "glass.py")
    if not os.path.isfile(prompt) or not os.path.isfile(marker):
        raise SystemExit(
            "II는 프로그램 폴더 안에서만 실행할 수 있습니다. "
            "prompts\\피드.md 와 glass.py 가 있는 폴더의 app.py 를 실행하세요."
        )
    return root
