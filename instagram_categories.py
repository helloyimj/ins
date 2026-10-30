"""자동 제작 카테고리. 국내여행·맛집 캡션은 prompts/캡션_*.md, 그 외는 피드.md."""

CATEGORIES = ("국내여행", "요리", "핫토픽", "맛집")
DEFAULT_CATEGORY = "국내여행"

# 피드.md 가 아는 종류. 블로그 카테고리 이름을 그 골격에 맞춘다.
FEED_KIND = {
    "국내여행": "짧은분위기",
    "요리": "상품",
    "핫토픽": "짧은분위기",
    "맛집": "맛집",
}


def normalize(name):
    text = (name or DEFAULT_CATEGORY).strip() or DEFAULT_CATEGORY
    if text not in CATEGORIES:
        raise RuntimeError(
            "카테고리는 국내여행, 요리, 핫토픽, 맛집 중에서 고르세요."
        )
    return text


def feed_kind(name):
    return FEED_KIND[normalize(name)]
