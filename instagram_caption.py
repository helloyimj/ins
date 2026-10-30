"""캡션을 만든다. 국내여행·맛집은 prompts/캡션_*.md, 그 외는 prompts/피드.md."""

from __future__ import annotations

import os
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


def restaurant_prompt_path():
    return os.path.join(paths.app_dir(), "prompts", "캡션_맛집.md")


def _fill_travel(template, place, region, season):
    return (
        template.replace("{place_name}", place or "없음")
        .replace("{region}", region or "없음")
        .replace("{season_time}", season or "없음")
    )


def _fill_restaurant_caption(template, place, region, menu, feature):
    return (
        template.replace("{place_name}", place or "없음")
        .replace("{region}", region or "없음")
        .replace("{menu_name}", menu or "없음")
        .replace("{feature}", feature or "없음")
    )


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
    if category == "맛집":
        place = (memo.get("name") or "").strip()
        region = (memo.get("place") or "").strip()
        menu = (memo.get("menu") or "").strip()
        feature = (memo.get("feature") or "").strip()
        system = _fill_restaurant_caption(
            _read_caption_template(restaurant_prompt_path(), "맛집"),
            place,
            region,
            menu,
            feature,
        )
        user = "\n".join(
            [
                f"가게명: {place or '없음'}",
                f"지역: {region or '없음'}",
                f"메뉴: {menu or '없음'}",
                f"가게 특색: {feature or '없음'}",
            ]
        )
        if not place:
            user += "\n가게명이 없으면 가게명을 지어내지 마세요."
        if not region:
            user += "\n지역이 없으면 지역 해시태그를 만들지 마세요."
        if not feature:
            user += "\n가게 특색이 없으면 특색 문장을 만들지 마세요."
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


def write_job_caption(job):
    """폴더의 메모로 캡션을 써 caption.txt 에 저장한다."""
    from ii_ai import generate_text

    folder = job["folder"]
    system, user = _caption_request(job)
    print(f"캡션 작성: {job['name']}")
    raw = generate_text(user, system=system)
    import instagram_guard
    import instagram_rules

    spec = instagram_rules.load()
    category = ((job.get("memo") or {}).get("category") or "").strip()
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
