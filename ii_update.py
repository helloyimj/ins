"""설치본이 새 버전 주소를 확인하고, 프로그램 파일만 바꿉니다."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import zipfile

import paths
import version

KEEP_DIRS = ("chrome_profile", "photos", "published", "ig_queue", "ig_inbox")


def _config_path():
    return os.path.join(paths.app_dir(), "update.json")


def manifest_url():
    path = _config_path()
    if not os.path.isfile(path):
        return ""
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return ""
    return str(data.get("manifest") or "").strip()


def _parts(text):
    numbers = []
    for piece in str(text).strip().lstrip("vV").split("."):
        digits = "".join(char for char in piece if char.isdigit())
        numbers.append(int(digits or 0))
    return tuple(numbers)


def _newer(remote, local):
    left = _parts(remote)
    right = _parts(local)
    width = max(len(left), len(right))
    left += (0,) * (width - len(left))
    right += (0,) * (width - len(right))
    return left > right


def _allowed_url(url):
    return url.startswith("https://") or url.startswith("http://")


def _fetch_json(url):
    import requests

    response = requests.get(url, timeout=30)
    response.raise_for_status()
    return response.json()


def check():
    """새 버전이 있으면 안내 문장을, 아니면 빈 문자열을 돌려준다."""
    if not getattr(sys, "frozen", False):
        return ""
    url = manifest_url()
    if not url or not _allowed_url(url):
        return ""
    try:
        data = _fetch_json(url)
    except Exception:
        return ""
    remote = str(data.get("version") or "").strip()
    if remote and _newer(remote, version.APP_VERSION):
        return f"새 버전 {remote} 이 있습니다. 업데이트를 누르면 받습니다."
    return ""


def prepare():
    """받아 둔 새 파일 폴더를 돌려준다. 받을 것이 없으면 None."""
    if not getattr(sys, "frozen", False):
        print("이 창은 파이썬으로 실행 중입니다.")
        print("더블클릭용 프로그램은 dist\\II\\II.exe 입니다. 업데이트는 그 프로그램에서 받습니다.")
        return None
    url = manifest_url()
    if not url:
        print("업데이트 주소가 없습니다. 프로그램 폴더의 update.json 에 버전 파일 주소를 적으세요.")
        return None
    if not _allowed_url(url):
        print("업데이트 주소는 http 또는 https 여야 합니다.")
        return None
    print("버전을 확인합니다.")
    data = _fetch_json(url)
    remote = str(data.get("version") or "").strip()
    package = str(data.get("url") or "").strip()
    notes = str(data.get("notes") or "").strip()
    if not remote:
        print("버전 파일에 version 이 없습니다.")
        return None
    if not _newer(remote, version.APP_VERSION):
        print(f"이미 최신 버전입니다. 현재 {version.APP_VERSION}")
        return None
    if not _allowed_url(package):
        print(f"{remote} 버전이 있지만 설치 파일 주소가 아직 없습니다.")
        return None
    if notes:
        print(notes)
    print(f"{version.APP_VERSION} → {remote} 파일을 받습니다.")
    return _download(package)


def _download(url):
    import requests

    folder = tempfile.mkdtemp(prefix="ii-update-")
    archive = os.path.join(folder, "II.zip")
    response = requests.get(url, timeout=180, stream=True)
    response.raise_for_status()
    size = 0
    with open(archive, "wb") as handle:
        for chunk in response.iter_content(chunk_size=1024 * 256):
            if not chunk:
                continue
            size += len(chunk)
            if size > 800 * 1024 * 1024:
                raise RuntimeError("업데이트 파일이 너무 큽니다.")
            handle.write(chunk)
    extracted = os.path.join(folder, "files")
    os.makedirs(extracted, exist_ok=True)
    with zipfile.ZipFile(archive) as packed:
        for info in packed.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or name.startswith("../") or "/../" in f"/{name}":
                raise RuntimeError("업데이트 파일 경로가 올바르지 않습니다.")
        packed.extractall(extracted)
    payload = extracted
    if not os.path.isfile(os.path.join(payload, "II.exe")):
        nested = os.path.join(extracted, "II")
        if os.path.isfile(os.path.join(nested, "II.exe")):
            payload = nested
    if not os.path.isfile(os.path.join(payload, "II.exe")):
        raise RuntimeError("업데이트 파일 안에 II.exe 가 없습니다.")
    print("파일을 받았습니다. 적용하면 프로그램이 다시 시작됩니다.")
    return payload


def launch_apply(payload):
    root = paths.app_dir()
    bat_path = os.path.join(tempfile.gettempdir(), "ii_apply_update.bat")
    excluded = " ".join(KEEP_DIRS)
    lines = [
        "@echo off",
        "chcp 65001 >nul",
        f'set "PID={os.getpid()}"',
        f'set "ROOT={root}"',
        f'set "SRC={payload}"',
        ":wait",
        'tasklist /FI "PID eq %PID%" | find "%PID%" >nul',
        "if not errorlevel 1 (",
        "  ping 127.0.0.1 -n 2 >nul",
        "  goto wait",
        ")",
        f'robocopy "%SRC%" "%ROOT%" /E /NFL /NDL /NJH /NJS /XD {excluded} /XF update.json',
        'start "" "%ROOT%\\II.exe"',
    ]
    with open(bat_path, "w", encoding="utf-8") as handle:
        handle.write("\r\n".join(lines) + "\r\n")
    flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
    subprocess.Popen(["cmd", "/c", bat_path], close_fds=True, creationflags=flags)
