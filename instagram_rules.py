"""예약 규칙. 토큰과 계정은 넣지 않는다."""

from __future__ import annotations

import json
import os
import random
from datetime import datetime, timedelta

import paths

DEFAULTS = {
    "carousel": 1,
    "hashtags_on": False,
    "hashtag_count": 0,
    "posts_per_day": 1,
    "mode": "window",
    "window_start": "11:00",
    "window_end": "20:00",
    "fixed_time": "18:00",
    "jitter_minutes": 12,
    "retry_minutes": 30,
    "token_warn_days": 7,
}


def _path():
    folder = os.path.join(paths.app_dir(), "ig_queue")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "rules.json")


def load():
    spec = dict(DEFAULTS)
    path = _path()
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as file:
                saved = json.load(file)
        except (OSError, json.JSONDecodeError):
            saved = {}
        if isinstance(saved, dict):
            spec.update({key: saved[key] for key in DEFAULTS if key in saved})
    spec["carousel"] = max(1, min(20, int(spec["carousel"])))
    spec["hashtag_count"] = max(0, min(5, int(spec["hashtag_count"])))
    spec["posts_per_day"] = max(1, min(20, int(spec["posts_per_day"])))
    spec["jitter_minutes"] = max(0, min(59, int(spec["jitter_minutes"])))
    spec["retry_minutes"] = max(0, min(24 * 60, int(spec["retry_minutes"])))
    spec["hashtags_on"] = bool(spec["hashtags_on"]) and spec["hashtag_count"] > 0
    if spec["mode"] not in ("window", "fixed"):
        spec["mode"] = "window"
    return spec


def save(spec):
    current = load()
    for key in DEFAULTS:
        if key in (spec or {}):
            current[key] = spec[key]
    current = load_from(current)
    with open(_path(), "w", encoding="utf-8") as file:
        json.dump(current, file, ensure_ascii=False, indent=2)
    return current


def load_from(raw):
    """저장 직전에 한 번 더 범위를 맞춘다."""
    spec = dict(DEFAULTS)
    spec.update({key: raw[key] for key in DEFAULTS if key in (raw or {})})
    path = _path()
    # load()를 다시 타면 방금 값이 덮인다. 범위만 여기서 맞춘다.
    spec["carousel"] = max(1, min(20, int(spec["carousel"])))
    spec["hashtag_count"] = max(0, min(5, int(spec["hashtag_count"])))
    spec["posts_per_day"] = max(1, min(20, int(spec["posts_per_day"])))
    spec["jitter_minutes"] = max(0, min(59, int(spec["jitter_minutes"])))
    spec["retry_minutes"] = max(0, min(24 * 60, int(spec["retry_minutes"])))
    spec["hashtags_on"] = bool(spec["hashtags_on"]) and spec["hashtag_count"] > 0
    if spec["mode"] not in ("window", "fixed"):
        spec["mode"] = "window"
    if not os.path.isdir(os.path.dirname(path)):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    return spec


def _minutes(text, fallback):
    raw = (text or fallback).strip()
    hour, minute = raw.split(":", 1)
    return max(0, min(24 * 60 - 1, int(hour) * 60 + int(minute)))


def plan_times(total, day_offset=0, spec=None, now=None, rng=None):
    """하루 N개를 시간대 안에서 정각을 피해 무작위로 고른다."""
    spec = spec or load()
    total = max(1, min(20, int(total)))
    per_day = max(1, min(total, int(spec["posts_per_day"])))
    jitter = int(spec["jitter_minutes"])
    rng = rng or random
    moment = now or datetime.now().replace(second=0, microsecond=0)
    day = (moment + timedelta(days=max(0, int(day_offset)))).date()
    times = []
    guard = 0
    while len(times) < total and guard < 60:
        guard += 1
        for slot in _day_slots(day, per_day, spec, jitter, rng):
            if slot > moment and len(times) < total:
                times.append(slot)
        day += timedelta(days=1)
    return times


def _off_hour(minute, low, high, rng):
    """정각이면 구간 안에서 몇 분만 민다."""
    if minute % 60 != 0 or high - low < 8:
        return minute
    shifted = minute + rng.randint(4, 19)
    if shifted > high:
        shifted = minute - rng.randint(4, 19)
    return min(high, max(low, shifted))


def _day_slots(day, per_day, spec, jitter, rng):
    if spec.get("mode") == "fixed":
        center = _minutes(spec.get("fixed_time"), "18:00")
        spread = max(int(jitter or 0), 20)
        low = max(0, center - spread)
        high = min(24 * 60 - 1, center + spread + max(0, per_day - 1) * 70)
    else:
        low = _minutes(spec.get("window_start"), "11:00")
        high = _minutes(spec.get("window_end"), "20:00")
        if high <= low:
            high = min(24 * 60 - 1, low + 60)
    gap = 40 if per_day > 1 else 0
    if per_day > 1 and high - low < gap * (per_day - 1):
        gap = max(5, (high - low) // per_day)
    chosen = []
    for _index in range(per_day):
        picked = None
        for _try in range(50):
            minute = _off_hour(rng.randint(low, high), low, high, rng)
            if all(abs(minute - other) >= gap for other in chosen):
                picked = minute
                break
        if picked is None:
            picked = low
            while picked in chosen and picked < high:
                picked += 1
            picked = _off_hour(picked, low, high, rng)
        chosen.append(picked)
    chosen.sort()
    return [datetime.combine(day, datetime.min.time()) + timedelta(minutes=minute) for minute in chosen]
