"""발행 성공·실패 기록. 토큰과 계정은 적지 않는다."""

from __future__ import annotations

import json
import os
from datetime import datetime

import paths

MAX_ATTEMPTS = 3


def _path():
    folder = os.path.join(paths.app_dir(), "ig_queue")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "publish_log.json")


def _load():
    path = _path()
    if not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError):
        return []
    items = data.get("items") if isinstance(data, dict) else data
    return list(items or [])


def _save(items):
    with open(_path(), "w", encoding="utf-8") as file:
        json.dump({"items": items[-400:]}, file, ensure_ascii=False, indent=2)


def add(status, folder, category="", note="", retry_at=None, attempt=1):
    items = _load()
    items.append(
        {
            "at": datetime.now().replace(microsecond=0).isoformat(sep=" "),
            "status": status,
            "folder": os.path.abspath(folder),
            "category": category or "",
            "note": (note or "")[:300],
            "retry_at": retry_at.replace(microsecond=0).isoformat(sep=" ") if retry_at else "",
            "attempt": int(attempt),
        }
    )
    _save(items)


def due_retries(now=None, ignore_time=False):
    """아직 성공하지 않은 실패를 고른다. ignore_time 이면 대기 시각을 기다리지 않는다."""
    moment = now or datetime.now()
    latest = {}
    for item in _load():
        folder = os.path.abspath(item.get("folder") or "")
        if folder:
            latest[folder] = item
    found = []
    for folder, item in latest.items():
        if item.get("status") != "실패":
            continue
        if int(item.get("attempt") or 1) >= MAX_ATTEMPTS:
            continue
        if not ignore_time:
            text = (item.get("retry_at") or "").strip()
            if not text:
                continue
            when = datetime.fromisoformat(text)
            if when > moment:
                continue
        if os.path.isdir(folder):
            found.append(item)
    return found


def describe(limit=8):
    lines = []
    for item in _load()[-limit:]:
        name = os.path.basename(item.get("folder") or "")
        lines.append(f"{item.get('at')}  {item.get('status')}  {name}")
    return lines
