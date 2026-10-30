"""주제 메모로 사진과 캡션 폴더를 만든다. 영상은 만들지 않는다."""

from __future__ import annotations

import os
import random
import re
from datetime import datetime

import instagram_caption
import instagram_categories
import instagram_folder as folders
import paths


def _safe_name(topic, index):
    base = re.sub(r'[<>:"/\\|?*\n\r\t]', " ", (topic or "피드").strip())
    base = re.sub(r"\s+", " ", base).strip(" .")
    if not base:
        base = "피드"
    base = base[:24]
    stamp = datetime.now().strftime("%m%d_%H%M%S")
    return f"{stamp}_{index:02d}_{base}"


def photo_prompt_path(category):
    name = instagram_categories.normalize(category)
    return os.path.join(paths.app_dir(), "prompts", "사진", name + ".txt")


def travel_inputs(topic):
    """주제 칸을 여행지, 지역, 계절/시간대로 나눈다. '여행지 / 지역 / 시간대' 도 받는다."""
    text = re.sub(r"\s+", " ", (topic or "").strip())
    labeled = {}
    labels = {
        "여행지": "place",
        "지역": "region",
        "계절/시간대": "season",
        "계절": "season",
        "시간대": "season",
    }
    for line in (topic or "").splitlines():
        stripped = line.strip()
        if ":" not in stripped and "：" not in stripped:
            continue
        label, value = re.split(r"[:：]", stripped, maxsplit=1)
        key = labels.get(label.strip())
        if key and value.strip():
            labeled[key] = value.strip()
    if labeled.get("place"):
        return labeled["place"], labeled.get("region", ""), labeled.get("season", "")
    parts = [part.strip() for part in re.split(r"\s*/\s*", text) if part.strip()]
    if len(parts) >= 2:
        season = parts[2] if len(parts) > 2 else ""
        return parts[0], parts[1], season
    return text, "", ""


def _fill_travel(template, place, region, season):
    season_text = season or "없음. 여행지에 가장 어울리는 시간대로 선택"
    region_text = region or "없음"
    return (
        template.replace("{place_name}", place)
        .replace("{region}", region_text)
        .replace("{season_time}", season_text)
    )


def _shot_note(index):
    return (
        f"이번 컷은 {int(index)}번째입니다. 주제는 그대로 두고, "
        "서는 자리와 거리만 다르게 하세요. 빛은 현장의 평범한 빛으로 유지하고 광채를 넣지 마세요."
    )


_PHOTO_TAIL = (
    " Photorealistic unedited smartphone photograph, vertical 4:5, taken in present-day South Korea. "
    "Natural color, normal contrast, real camera detail, ordinary light, no beauty filter. "
    "Korean buildings, tableware, food, and streets only. Handheld framing {index}."
)
_PHOTO_AVOID = (
    " Avoid: anime, manga, cartoon, illustration, painting, cel shading, 3D render, CGI, "
    "plastic skin, plastic food, beauty filter, soft glow, bloom, haze, dreamy bokeh, soft focus, "
    "oversaturated grade, cinematic fog, Japanese shrine, torii, pagoda, shoji, Japanese castle, "
    "Chinese temple, red lanterns, oriental fantasy architecture, unreadable text, letters, logo, watermark, collage."
)


def _as_photo(prompt, index):
    body = re.sub(r"\s+", " ", prompt or "").strip()
    body = re.sub(r"\bAvoid:.*$", "", body).strip()
    finished = f"{body[:1450]} {_PHOTO_TAIL.format(index=int(index))}{_PHOTO_AVOID}"
    return finished[:2000]


def _domestic_image_prompt(topic, index=1):
    from ii_ai import generate_text

    path = photo_prompt_path("국내여행")
    if not os.path.isfile(path):
        raise RuntimeError("사진 프롬프트 파일이 없습니다: " + path)
    place, region, season = travel_inputs(topic)
    if not place:
        raise RuntimeError("국내여행 자동 제작에는 여행지가 필요합니다.")
    system = _fill_travel(folders._read_text(path), place, region, season)
    print(f"   사진 프롬프트 파일: {path}")
    raw = generate_text(
        "위 입력과 규칙대로 이미지 프롬프트만 출력하세요. " + _shot_note(index),
        system=system,
    )
    prompt = re.sub(r"\s+", " ", raw or "").strip().strip('"')
    prompt = re.sub(r"^(프롬프트|prompt)\s*[:：]\s*", "", prompt, flags=re.I).strip()
    if not prompt:
        raise RuntimeError("국내여행 사진 프롬프트가 비어 있습니다.")
    print(f"   사진 문구: {prompt[:400]}")
    return prompt[:1800], place, region, season


def restaurant_inputs(topic):
    """주제 칸을 가게, 지역, 메뉴, 특색, 음식 특징으로 나눈다."""
    labels = {
        "가게명": "place",
        "가게": "place",
        "지역": "region",
        "메뉴": "menu",
        "메뉴명": "menu",
        "음식 특징": "detail",
        "음식특징": "detail",
        "특징": "detail",
        "가게 특색": "feature",
        "특색": "feature",
    }
    found = {}
    plain = []
    chunks = re.split(r"[\n/／]", topic or "")
    for chunk in chunks:
        piece = chunk.strip()
        if not piece:
            continue
        matched = re.match(r"^([^:：]{1,12})[:：]\s*(.+)$", piece)
        key = labels.get(matched.group(1).strip()) if matched else None
        if key and matched.group(2).strip():
            found[key] = matched.group(2).strip()
        else:
            plain.append(piece)
    if not found:
        if len(plain) == 1:
            found["menu"] = plain[0]
        elif len(plain) == 2:
            found["menu"], found["feature"] = plain
        elif len(plain) == 3:
            found["place"], found["region"], found["menu"] = plain
        elif len(plain) >= 4:
            found["place"], found["region"], found["menu"], found["feature"] = plain[:4]
            if len(plain) > 4:
                found["detail"] = plain[4]
    else:
        if len(plain) == 1 and not found.get("menu"):
            found["menu"] = plain[0]
        else:
            empty = [key for key in ("place", "region", "menu", "feature", "detail") if not found.get(key)]
            for key, value in zip(empty, plain):
                found[key] = value
    detail = found.get("detail") or found.get("feature") or ""
    return (
        found.get("place", ""),
        found.get("region", ""),
        found.get("menu", ""),
        found.get("feature", ""),
        detail,
    )


def _fill_restaurant(template, menu, detail):
    detail_text = detail or "메뉴 이름으로 알 수 있는 상차림만. 입력에 없는 재료는 단정하지 말 것"
    return template.replace("{menu_name}", menu or "없음").replace("{food_detail}", detail_text)


def _split_prompt_negative(raw):
    text = (raw or "").replace("\r\n", "\n").strip()
    text = re.sub(r"^```[a-zA-Z]*\n|\n```$", "", text).strip()
    negative = ""
    prompt = ""
    neg = re.search(r"NEGATIVE\s*[:：]\s*(.+)$", text, re.I | re.S)
    pos = re.search(r"PROMPT\s*[:：]\s*(.+?)(?=\n\s*NEGATIVE\s*[:：]|$)", text, re.I | re.S)
    if pos:
        prompt = re.sub(r"\s+", " ", pos.group(1)).strip().strip('"')
    if neg:
        negative = re.sub(r"\s+", " ", neg.group(1)).strip().strip('"')
    if not prompt:
        prompt = re.sub(r"\s+", " ", text).strip()
    return prompt, negative


def _restaurant_image_prompt(topic, index=1):
    from ii_ai import generate_text

    path = photo_prompt_path("맛집")
    if not os.path.isfile(path):
        raise RuntimeError("사진 프롬프트 파일이 없습니다: " + path)
    shop, region, menu, feature, detail = restaurant_inputs(topic)
    if not menu:
        raise RuntimeError("맛집 자동 제작에는 메뉴가 필요합니다. 가게 / 지역 / 메뉴 / 특색 으로 적으세요.")
    system = _fill_restaurant(folders._read_text(path), menu, detail)
    print(f"   사진 프롬프트 파일: {path}")
    raw = generate_text(
        "위 입력과 규칙대로 PROMPT와 NEGATIVE 두 줄만 출력하세요. " + _shot_note(index),
        system=system,
    )
    prompt, negative = _split_prompt_negative(raw)
    if not prompt:
        raise RuntimeError("맛집 사진 프롬프트가 비어 있습니다.")
    print(f"   사진 문구: {prompt[:400]}")
    if negative:
        print(f"   제외 문구: {negative[:240]}")
    saved = "PROMPT: " + prompt
    if negative:
        saved += "\nNEGATIVE: " + negative
        prompt = prompt[:1400] + " Avoid: " + negative
    return prompt[:1800], saved, shop, region, menu, feature, detail


def _image_prompt(topic, category, index=1):
    if category == "국내여행":
        prompt, _place, _region, _season = _domestic_image_prompt(topic, index)
        finished = _as_photo(prompt, index)
        return finished, finished
    if category == "맛집":
        prompt, saved, _shop, _region, _menu, _feature, _detail = _restaurant_image_prompt(topic, index)
        finished = _as_photo(prompt, index)
        return finished, saved + "\nUSED: " + finished
    path = photo_prompt_path(category)
    if not os.path.isfile(path):
        raise RuntimeError("사진 프롬프트 파일이 없습니다: " + path)
    lines = []
    for line in folders._read_text(path).splitlines():
        if line.strip().startswith("#"):
            continue
        lines.append(line)
    template = re.sub(r"\s+", " ", " ".join(lines)).strip()
    if not template:
        raise RuntimeError("사진 프롬프트가 비어 있습니다: " + path)
    text = re.sub(r"\s+", " ", (topic or "").strip())
    prompt = template.replace("{주제}", text).replace("{카테고리}", category)
    prompt += f" Handheld framing {int(index)}, same real place, a different standing position."
    finished = _as_photo(prompt, index)
    print(f"   사진 프롬프트 파일: {path}")
    print(f"   사진 문구: {finished[:400]}")
    return finished, finished


def create_folder(topic, index=1, category=instagram_categories.DEFAULT_CATEGORY):
    """ig_inbox 아래에 01.jpg, memo.txt, caption.txt 를 만든다."""
    from ii_ai import generate_image as generate_blog_image

    title = (topic or "").strip()
    category = instagram_categories.normalize(category)
    if not title:
        raise RuntimeError("자동 제작에는 위쪽 주제 칸이 필요합니다.")
    place, region, season = ("", "", "")
    menu, feature, detail = ("", "", "")
    if category == "국내여행":
        place, region, season = travel_inputs(title)
        if not place:
            raise RuntimeError("국내여행 자동 제작에는 여행지가 필요합니다.")
    elif category == "맛집":
        place, region, menu, feature, detail = restaurant_inputs(title)
        if not menu:
            raise RuntimeError("맛집 자동 제작에는 메뉴가 필요합니다. 가게 / 지역 / 메뉴 / 특색 으로 적으세요.")
    root = folders.inbox_root()
    folder = os.path.join(root, _safe_name(place or menu or title, index))
    os.makedirs(folder, exist_ok=False)
    image_path = os.path.join(folder, "01.jpg")
    print(f"자동 제작 폴더: {os.path.basename(folder)}  [{category}]")
    try:
        folders.write_memo(
            folder,
            {
                "kind": "" if category in ("국내여행", "맛집") else instagram_categories.feed_kind(category),
                "category": category if category in ("국내여행", "맛집") else "",
                "name": (place if category == "맛집" else (place or title))[:40],
                "place": region,
                "season": season,
                "menu": menu,
                "detail": detail,
                "feature": feature,
                "memo": "" if category in ("국내여행", "맛집") else f"[{category}] {title}",
                "experience": "",
                "mention": "",
                "hashtags": "",
            },
        )
        prompt, saved = _image_prompt(title, category, index)
        with open(os.path.join(folder, "photo_prompt.txt"), "w", encoding="utf-8", newline="\n") as file:
            file.write(saved.strip() + "\n")
        image = generate_blog_image(prompt, seed=random.randrange(1, 2_000_000_000))
        if not image:
            raise RuntimeError("사진을 만들지 못했습니다.")
        with open(image_path, "wb") as file:
            file.write(image)
        job = folders.load_job(folder)
        instagram_caption.write_job_caption(job)
    except Exception:
        if not os.path.isfile(image_path):
            import shutil

            shutil.rmtree(folder, ignore_errors=True)
        raise
    caption_path = os.path.join(folder, "caption.txt")
    print(f"캡션 파일: {caption_path}")
    try:
        with open(caption_path, encoding="utf-8") as file:
            preview = file.read().strip()
    except OSError:
        preview = ""
    if preview:
        print(preview)
    return folder
