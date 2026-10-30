"""장기 토큰 만료 경고와 갱신. 토큰 문장은 로그에 남기지 않는다."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta

import instagram_rules
import instagram_secrets as secrets
import paths

_TRIED = False
LONG_LIVED_DAYS = 60


def _meta_path():
    folder = os.path.join(paths.app_dir(), "ig_queue")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "token_meta.json")


def _read_meta():
    path = _meta_path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_meta(expires_at):
    with open(_meta_path(), "w", encoding="utf-8") as file:
        json.dump({"expires_at": expires_at.replace(microsecond=0).isoformat(sep=" ")}, file)


def expires_at():
    """만료 시각. 기록만 읽고, 토큰은 읽지 않는다."""
    text = (_read_meta().get("expires_at") or "").strip()
    if text:
        return datetime.fromisoformat(text)
    written = secrets.credential_written()
    if written is None or not secrets.connected():
        return None
    when = written + timedelta(days=LONG_LIVED_DAYS)
    _write_meta(when)
    return when


def try_refresh():
    """유효한 장기 토큰이 있으면 갱신한다. 값과 주소는 출력하지 않는다."""
    global _TRIED
    if _TRIED or not secrets.connected():
        return False
    _TRIED = True
    user_id, token = secrets.load_connection()
    if not user_id or not token:
        return False
    try:
        import requests

        response = requests.get(
            "https://graph.instagram.com/refresh_access_token",
            params={"grant_type": "ig_refresh_token", "access_token": token},
            timeout=30,
        )
        if response.status_code >= 400:
            return False
        payload = response.json()
        fresh = (payload.get("access_token") or "").strip()
        seconds = int(payload.get("expires_in") or 0)
        if not fresh or seconds <= 0:
            return False
        secrets.save_connection(user_id, fresh)
        _write_meta(datetime.now() + timedelta(seconds=seconds))
        return True
    except Exception:
        return False
    finally:
        token = ""


def status_line():
    """화면 로그에 넣을 한 줄. 토큰이 없으면 빈 문자열."""
    if not secrets.connected():
        return ""
    when = expires_at()
    if when is None:
        return ""
    left = (when.date() - datetime.now().date()).days
    warn = int(instagram_rules.load()["token_warn_days"])
    if left <= warn:
        if try_refresh():
            return "만료가 가까워 장기 토큰을 갱신했습니다."
        if left < 0:
            return "장기 토큰이 만료되었습니다. 자격 증명에 새 토큰을 저장하세요."
        return f"장기 토큰이 {left}일 뒤 만료됩니다."
    return ""
