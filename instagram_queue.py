"""예약 시각은 이 프로그램의 ig_queue 에만 둔다. 토큰은 넣지 않는다."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta

import paths

QUEUE_NAME = "queue.json"


def queue_dir():
    path = os.path.join(paths.app_dir(), "ig_queue")
    os.makedirs(path, exist_ok=True)
    return path


def queue_path():
    return os.path.join(queue_dir(), QUEUE_NAME)


def _load():
    path = queue_path()
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as file:
        data = json.load(file)
    items = data.get("items") if isinstance(data, dict) else data
    return list(items or [])


def _save(items):
    path = queue_path()
    with open(path, "w", encoding="utf-8") as file:
        json.dump({"items": items}, file, ensure_ascii=False, indent=2)


def _parse_when(value):
    text = (value or "").strip()
    if not text:
        return None
    return datetime.fromisoformat(text)


def schedule_times(day_offset, count):
    """블로그 schedule_publish 와 같이, 기준 시각의 1시간 뒤부터 한 시간 간격."""
    day_offset = max(0, min(10, int(day_offset)))
    count = max(1, min(20, int(count)))
    start = datetime.now().replace(second=0, microsecond=0) + timedelta(days=day_offset)
    return [start + timedelta(hours=offset) for offset in range(1, count + 1)]


def enqueue(folders, day_offset):
    """폴더 목록에 시작일 기준 한 시간 간격 시각을 붙인다."""
    folders = [os.path.abspath(path) for path in folders]
    times = schedule_times(day_offset, len(folders))
    items = [item for item in _load() if item.get("status") == "waiting"]
    waiting = {os.path.abspath(item.get("folder") or "") for item in items}
    added = []
    for folder, when in zip(folders, times):
        if folder in waiting:
            for item in items:
                if os.path.abspath(item.get("folder") or "") == folder:
                    item["when"] = when.isoformat(sep=" ")
                    added.append((folder, when))
                    break
            continue
        items.append(
            {
                "folder": folder,
                "when": when.isoformat(sep=" "),
                "status": "waiting",
            }
        )
        added.append((folder, when))
    _save(items)
    return added


def waiting_when(folder):
    """이 폴더에 붙어 있는 예약 시각. 없으면 None."""
    folder = os.path.abspath(folder)
    for item in _load():
        if item.get("status") != "waiting":
            continue
        if os.path.abspath(item.get("folder") or "") != folder:
            continue
        return _parse_when(item.get("when"))
    return None


def future_folders(now=None):
    """아직 시각이 안 된 예약 폴더."""
    moment = now or datetime.now()
    found = set()
    for item in _load():
        if item.get("status") != "waiting":
            continue
        when = _parse_when(item.get("when"))
        folder = os.path.abspath(item.get("folder") or "")
        if when and when > moment and folder:
            found.add(folder)
    return found


def due_folders(now=None):
    moment = now or datetime.now()
    found = []
    for item in _load():
        if item.get("status") != "waiting":
            continue
        when = _parse_when(item.get("when"))
        folder = os.path.abspath(item.get("folder") or "")
        if when and when <= moment and os.path.isdir(folder):
            found.append(folder)
    return found


def mark(folder, status):
    folder = os.path.abspath(folder)
    items = _load()
    for item in items:
        if os.path.abspath(item.get("folder") or "") == folder and item.get("status") == "waiting":
            item["status"] = status
    _save(items)


def enqueue_at(pairs):
    """폴더와 시각을 그대로 예약한다. 한 시간 간격으로 다시 짜지 않는다."""
    items = [item for item in _load() if item.get("status") == "waiting"]
    waiting = {os.path.abspath(item.get("folder") or ""): item for item in items}
    added = []
    for folder, when in pairs:
        folder = os.path.abspath(folder)
        when = when.replace(second=0, microsecond=0)
        if folder in waiting:
            waiting[folder]["when"] = when.isoformat(sep=" ")
        else:
            item = {"folder": folder, "when": when.isoformat(sep=" "), "status": "waiting"}
            items.append(item)
            waiting[folder] = item
        added.append((folder, when))
    _save(items)
    return added


def describe():
    lines = []
    for item in _load():
        if item.get("status") != "waiting":
            continue
        name = os.path.basename(item.get("folder") or "")
        lines.append(f"{item.get('when')}  {name}")
    return lines
