"""일시정지와 종료. 블로그 프로그램과 분리되어 있다."""

from __future__ import annotations

import threading
import time

SCHEDULE_DAY_MIN = 0
SCHEDULE_DAY_MAX = 10
SCHEDULE_COUNT = 5
SCHEDULE_COUNT_OPTIONS = tuple(range(1, 21))

_pause_requested = threading.Event()
_stop_requested = threading.Event()


class WorkStopped(Exception):
    """사용자가 종료를 눌러 작업을 중단했을 때."""


def request_pause():
    _pause_requested.set()


def resume_work():
    _pause_requested.clear()


def is_paused():
    return _pause_requested.is_set()


def request_stop():
    _stop_requested.set()
    _pause_requested.clear()


def clear_stop():
    _stop_requested.clear()


def is_stop_requested():
    return _stop_requested.is_set()


def check_stop():
    if _stop_requested.is_set():
        raise WorkStopped("사용자가 작업을 종료했습니다.")


def wait_if_paused():
    check_stop()
    if not _pause_requested.is_set():
        return
    print("일시정지. 이어하기 또는 종료를 누르면 다음으로 갑니다.")
    while _pause_requested.is_set():
        if _stop_requested.is_set():
            break
        time.sleep(0.3)
    check_stop()
    print("이어하기. 다음부터 진행합니다.")


def normalize_schedule_day_offset(day_offset):
    try:
        value = int(day_offset)
    except (TypeError, ValueError):
        value = 1
    return max(SCHEDULE_DAY_MIN, min(SCHEDULE_DAY_MAX, value))


def normalize_schedule_count(count):
    try:
        value = int(count)
    except (TypeError, ValueError):
        return SCHEDULE_COUNT
    return max(1, min(20, value))
