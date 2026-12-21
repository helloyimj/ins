"""캡션을 만든다. 맛집은 저장된 문구를 고르고, 그 외는 prompts/캡션_*.md 또는 피드.md."""

from __future__ import annotations

import json
import os
import random
import re

import paths
import instagram_folder as folders

_FENCE = re.compile(r"^```[a-zA-Z]*\n|\n```$", re.M)


def prompt_path():
    return os.path.join(paths.app_dir(), "prompts", "피드.md")


def system_prompt():
    path = prompt_path()
    if not os.path.isfile(path):
        raise RuntimeError(f"캡션 규칙 파일이 없습니다: {path}")
    with open(path, encoding="utf-8") as file:
        return file.read().strip()


def domestic_prompt_path():
    return os.path.join(paths.app_dir(), "prompts", "캡션_국내여행.md")


def _fill_travel(template, place, region, season):
    return (
        template.replace("{place_name}", place or "없음")
        .replace("{region}", region or "없음")
        .replace("{season_time}", season or "없음")
    )


_RESTAURANT_GAP = 10


def _restaurant_bank_path():
    return os.path.join(paths.app_dir(), "prompts", "맛집_문구.txt")


def _restaurant_recent_path():
    folder = os.path.join(paths.app_dir(), "ig_queue")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "restaurant_caption_recent.json")


def _restaurant_captions():
    path = _restaurant_bank_path()
    if not os.path.isfile(path):
        raise RuntimeError(f"맛집 문구 파일이 없습니다: {path}")
    with open(path, encoding="utf-8") as file:
        text = file.read().replace("\r\n", "\n").strip()
    blocks = []
    for block in re.split(r"\n\s*\n", text):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        lines[0] = re.sub(r"^\d+\.\s*", "", lines[0]).strip()
        if lines[0]:
            blocks.append("\n".join(lines))
    if not blocks:
        raise RuntimeError("맛집 문구가 비어 있습니다.")
    return blocks


def _load_recent_restaurant():
    path = _restaurant_recent_path()
    if not os.path.isfile(path):
        return []
    try:
        with open(path, encoding="utf-8") as file:
            data = json.load(file)
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(data, list):
        return []
    return [item for item in data if isinstance(item, str) and item.strip()]


def _save_recent_restaurant(items):
    path = _restaurant_recent_path()
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        json.dump(items[-_RESTAURANT_GAP:], file, ensure_ascii=False, indent=2)


def pick_restaurant_caption():
    """저장된 맛집 글 중 하나를 고른다. 최근 10개와는 겹치지 않는다."""
    pool = _restaurant_captions()
    recent = _load_recent_restaurant()
    blocked = set(recent[-_RESTAURANT_GAP:])
    choices = [item for item in pool if item not in blocked]
    if not choices:
        choices = [item for item in pool if not recent or item != recent[-1]]
    if not choices:
        choices = pool
    picked = random.choice(choices)
    recent.append(picked)
    _save_recent_restaurant(recent)
    return picked


def _read_caption_template(path, label):
    if not os.path.isfile(path):
        raise RuntimeError(f"{label} 캡션 규칙 파일이 없습니다: {path}")
    with open(path, encoding="utf-8") as file:
        return file.read().strip()


def _hash_note():
    import instagram_rules

    spec = instagram_rules.load()
    count = spec["hashtag_count"] if spec["hashtags_on"] else 0
    return (
        f"\n해시태그는 {count}개만 쓰세요. 0개면 해시태그 줄을 쓰지 마세요.\n"
        "광고, 협찬, 할인, 치료, 완치, 효능, 처방 표현은 쓰지 마세요."
    )


def _caption_request(job):
    memo = job.get("memo") or {}
    category = (memo.get("category") or "").strip()
    if category == "국내여행":
        place = (memo.get("name") or "").strip()
        region = (memo.get("place") or "").strip()
        season = (memo.get("season") or "").strip()
        system = _fill_travel(
            _read_caption_template(domestic_prompt_path(), "국내여행"),
            place,
            region,
            season,
        )
        user = "\n".join(
            [
                f"여행지: {place or '없음'}",
                f"지역: {region or '없음'}",
                f"계절/시간대: {season or '없음'}",
            ]
        )
        photo = os.path.join(job["folder"], "photo_prompt.txt")
        if os.path.isfile(photo):
            scene = folders._read_text(photo).strip()
            if scene:
                user += "\n사진 화면: " + re.sub(r"\s+", " ", scene)[:500]
                user += "\n캡션 분위기는 이 사진 화면과 맞게 쓰세요."
        return system, user + _hash_note()
    if category in ("요리", "핫토픽"):
        path = os.path.join(paths.app_dir(), "prompts", f"캡션_{category}.md")
        template = _read_caption_template(path, category)
        place = (memo.get("name") or "").strip() or "없음"
        memo_text = (memo.get("memo") or "").strip() or "없음"
        system = template.replace("{place_name}", place).replace("{memo}", memo_text)
        user = "\n".join([f"주제: {place}", f"사진 파일: {memo_text}"])
        return system, user + _hash_note()
    return system_prompt(), folders.memo_prompt(memo, job["name"]) + _hash_note()


def _clean(text):
    body = (text or "").replace("\r\n", "\n").strip()
    body = _FENCE.sub("", body).strip()
    if body.startswith("```"):
        body = body.split("\n", 1)[-1]
    if body.endswith("```"):
        body = body[: body.rfind("```")].strip()
    return body.strip()


_CAPTION_EMOJIS = (
    "😀", "😁", "😂", "🤣", "😊", "😍", "🥰", "😘", "😜", "🤗",
    "😎", "🤩", "😇", "🙂", "😋", "🤤", "😌", "😏", "🥳", "😴",
    "👍", "👏", "🙌", "💪", "✌️", "🤞", "🤝", "🙏", "💯", "🔥",
    "✨", "🌟", "💫", "⭐", "🌈", "☀️", "🌸", "🍀", "🍃", "🍂",
    "🍎", "🍓", "🍋", "🍉", "🍇", "🍒", "🍑", "🥝", "🥑", "🍔",
    "🍕", "🍣", "🍜", "☕", "🍰", "🍦", "🍺", "🥂", "🍽️", "🍱",
    "📷", "📸", "🎬", "🎵", "🎶", "✈️", "🚗", "🏡", "🏖️", "⛰️",
    "❤️", "🧡", "💛", "💚", "💙", "💜", "🖤", "🤍", "🤎", "❣️",
)


def pick_emoji_caption(count=3):
    """랜덤 이모지 count개를 골라 캡션으로 쓴다."""
    pool = list(_CAPTION_EMOJIS)
    random.shuffle(pool)
    return "".join(pool[: max(1, int(count))])


def write_job_caption(job):
    """당분간 프롬프트·맛집 문구·Cloudflare 없이 랜덤 이모지 3개만 넣는다."""
    folder = job["folder"]
    category = ((job.get("memo") or {}).get("category") or "").strip()
    print(f"캡션 작성: {job['name']}")
    # 당분간 전체 주석: 프롬프트 / 맛집 문구 / Cloudflare 캡션
    # if category == "맛집":
    #     raw = pick_restaurant_caption()
    #     print("맛집 글은 저장된 문구에서 넣습니다. Cloudflare는 쓰지 않습니다.")
    # else:
    #     from ii_ai import generate_text
    #
    #     system, user = _caption_request(job)
    #     raw = generate_text(user, system=system)
    raw = pick_emoji_caption(3)
    print("당분간 캡션은 랜덤 이모지 3개만 넣습니다.")
    import instagram_guard
    import instagram_rules

    spec = instagram_rules.load()
    caption, hit = instagram_guard.finish_caption(
        _clean(raw),
        category,
        spec["hashtags_on"],
        spec["hashtag_count"],
    )
    if hit:
        print("금지어가 있어 그 줄을 뺐습니다.")
    if not caption:
        raise RuntimeError(f"캡션이 비어 있습니다: {job['name']}")
    path = folders.write_caption(folder, caption)
    print(f"캡션 저장: {path}")
    return path
