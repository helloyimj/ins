"""캡션의 해시태그 개수와 광고·의료성 문구를 맞춘다."""

from __future__ import annotations

import re

BANNED = (
    "광고",
    "협찬",
    "체험단",
    "할인",
    "최저가",
    "특가",
    "무료배송",
    "구매하기",
    "지금 구매",
    "치료",
    "완치",
    "효능",
    "처방",
    "약효",
    "의학적",
    "다이어트 보장",
    "부작용 없",
    "강추",
    "무조건",
    "인생맛집",
    "인생 맛집",
    "놓치면 후회",
    "꼭 가야",
)

_TAG = re.compile(r"#([0-9A-Za-z가-힣_]+)")
_FALLBACK = {
    "국내여행": "이 장면이 오래 남을 것 같다.",
    "맛집": "오랜만에 들렀다.",
    "요리": "오늘 만든 상차림이다.",
    "핫토픽": "오늘 눈에 들어온 장면이다.",
}


def scrub(caption, category=""):
    """금지어가 있는 본문 줄은 뺀다. 해시태그 줄은 남겨 둔다."""
    kept = []
    hit = False
    for line in (caption or "").splitlines():
        if line.strip().startswith("#"):
            kept.append(line)
            continue
        if any(word in line for word in BANNED):
            hit = True
            continue
        kept.append(line)
    text = "\n".join(kept).strip()
    body = "\n".join(line for line in text.splitlines() if not line.strip().startswith("#")).strip()
    if hit and not body:
        text = _FALLBACK.get(category or "", "오늘 남기고 싶은 장면이다.")
        tags = [line for line in kept if line.strip().startswith("#")]
        if tags:
            text = text + "\n\n" + "\n".join(tags)
    return text.strip(), hit


def clamp_hashtags(caption, enabled, count):
    """해시태그는 켜면 최대 5개, 끄면 한 개도 남기지 않는다."""
    limit = 0 if not enabled else max(0, min(5, int(count)))
    body = []
    tags = []
    for line in (caption or "").splitlines():
        found = _TAG.findall(line)
        if found and line.strip().startswith("#"):
            tags.extend(found)
            continue
        body.append(line)
    text = "\n".join(body).strip()
    if limit <= 0 or not tags:
        return text
    chosen = []
    for tag in tags:
        if tag not in chosen:
            chosen.append(tag)
        if len(chosen) >= limit:
            break
    return text + "\n\n" + " ".join(f"#{tag}" for tag in chosen)


def finish_caption(caption, category, enabled, count):
    text, hit = scrub(caption, category)
    return clamp_hashtags(text, enabled, count), hit
