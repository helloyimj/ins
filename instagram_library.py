"""카테고리 사진 폴더. 발행에 성공한 파일만 published 로 옮긴다."""

from __future__ import annotations

import os
import random
import shutil
from datetime import datetime

import instagram_categories
import instagram_folder as folders
import paths

IMAGE_EXTS = folders.IMAGE_EXTS
SOURCES_NAME = "sources.txt"


def photos_root():
    path = os.path.join(paths.app_dir(), "photos")
    os.makedirs(path, exist_ok=True)
    for name in instagram_categories.CATEGORIES:
        os.makedirs(os.path.join(path, name), exist_ok=True)
    return path


def published_root():
    path = os.path.join(paths.app_dir(), "published")
    os.makedirs(path, exist_ok=True)
    return path


def pending_images(category):
    category = instagram_categories.normalize(category)
    folder = os.path.join(photos_root(), category)
    found = []
    for name in sorted(os.listdir(folder)):
        if name.startswith("."):
            continue
        path = os.path.join(folder, name)
        ext = os.path.splitext(name)[1].lower()
        if os.path.isfile(path) and ext in IMAGE_EXTS:
            found.append(os.path.abspath(path))
    return found


def pending_videos(category):
    """카테고리 폴더에 넣어 둔 mp4. 영상 하나가 게시물 하나가 된다."""
    category = instagram_categories.normalize(category)
    folder = os.path.join(photos_root(), category)
    found = []
    for name in sorted(os.listdir(folder)):
        if name.startswith("."):
            continue
        path = os.path.join(folder, name)
        ext = os.path.splitext(name)[1].lower()
        if os.path.isfile(path) and ext in folders.VIDEO_EXTS:
            found.append(os.path.abspath(path))
    return found


_RESTAURANT_NEIGHBOR_GAP = 5


def _spaced_restaurant_images(images, count):
    """폴더 순서에서 한 장을 고르면 앞뒤 5장은 같은 선택에서 뺀다."""
    order = list(range(len(images)))
    random.shuffle(order)
    chosen = []
    blocked = set()
    span = _RESTAURANT_NEIGHBOR_GAP
    for index in order:
        if index in blocked:
            continue
        chosen.append(index)
        blocked.update(range(index - span, index + span + 1))
        if len(chosen) >= count:
            break
    random.shuffle(chosen)
    return [images[index] for index in chosen]


def stage_posts(category, posts, carousel):
    """사진 carousel장씩 posts개를 잡아 ig_inbox 로 복사한다. 원본은 .hold 에 둔다."""
    category = instagram_categories.normalize(category)
    carousel = max(1, min(20, int(carousel)))
    posts = max(1, min(20, int(posts)))
    made = []
    # 영상은 직접 넣어 둔 것이라 먼저 올린다. 한 개가 게시물 하나.
    for path in pending_videos(category)[:posts]:
        made.append(_stage_one(category, [path], len(made) + 1))
    posts -= len(made)
    if posts <= 0:
        return made
    images = pending_images(category)
    if category == "맛집" and images:
        images = _spaced_restaurant_images(images, posts * carousel)
        print("맛집 사진은 무작위로 집고, 고른 파일의 앞뒤 5장은 빼 둡니다.")
    possible = len(images) // carousel
    if possible <= 0:
        return made
    posts = min(posts, possible)
    for index in range(posts):
        batch = images[index * carousel : (index + 1) * carousel]
        made.append(_stage_one(category, batch, len(made) + 1))
    return made


def _stage_one(category, batch, index):
    stamp = datetime.now().strftime("%m%d_%H%M%S")
    category_dir = os.path.join(photos_root(), category)
    hold = os.path.join(category_dir, ".hold", f"{stamp}_{index:02d}")
    os.makedirs(hold, exist_ok=True)
    held = []
    inbox = ""
    try:
        for path in batch:
            dest = os.path.join(hold, os.path.basename(path))
            shutil.move(path, dest)
            held.append(os.path.abspath(dest))
        title = os.path.splitext(os.path.basename(held[0]))[0]
        title = title.replace("_", " ").strip() or category
        inbox = os.path.join(folders.inbox_root(), f"{stamp}_{index:02d}_{_safe(title)}")
        os.makedirs(inbox, exist_ok=False)
        for number, path in enumerate(held, start=1):
            ext = os.path.splitext(path)[1].lower() or ".jpg"
            shutil.copy2(path, os.path.join(inbox, f"{number:02d}{ext}"))
        with open(os.path.join(inbox, SOURCES_NAME), "w", encoding="utf-8", newline="\n") as file:
            file.write("\n".join(held) + "\n")
        names = ", ".join(os.path.basename(path) for path in held)
        folders.write_memo(
            inbox,
            {
                "kind": "",
                "category": category,
                "name": title[:40],
                "place": "",
                "memo": f"사진 파일: {names}",
                "experience": "",
                "mention": "",
                "hashtags": "",
            },
        )
    except Exception:
        for path in held:
            if os.path.isfile(path):
                shutil.move(path, _unique(category_dir, os.path.basename(path)))
        shutil.rmtree(hold, ignore_errors=True)
        if inbox:
            shutil.rmtree(inbox, ignore_errors=True)
        raise
    print(f"사진 폴더에서 {len(held)}장을 집었습니다: {os.path.basename(inbox)}")
    return inbox


def _safe(text):
    base = "".join(ch if ch not in '<>:"/\\|?*' else " " for ch in text)
    base = " ".join(base.split()).strip(" .") or "피드"
    return base[:24]


def _sources(inbox):
    path = os.path.join(inbox, SOURCES_NAME)
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as file:
        return [line.strip() for line in file.read().splitlines() if line.strip()]


def _unique(folder, name):
    dest = os.path.join(folder, name)
    if not os.path.exists(dest):
        return dest
    stem, ext = os.path.splitext(name)
    for number in range(2, 100):
        dest = os.path.join(folder, f"{stem}_{number}{ext}")
        if not os.path.exists(dest):
            return dest
    return os.path.join(folder, f"{stem}_{datetime.now():%H%M%S}{ext}")


def _move_sources(inbox, dest_root):
    moved = 0
    for path in _sources(inbox):
        if not os.path.isfile(path):
            continue
        os.makedirs(dest_root, exist_ok=True)
        shutil.move(path, _unique(dest_root, os.path.basename(path)))
        moved += 1
        hold = os.path.dirname(path)
        if os.path.isdir(hold) and not os.listdir(hold):
            os.rmdir(hold)
    return moved


def archive(inbox):
    """발행에 성공한 원본을 published/카테고리 로 옮긴다."""
    sources = _sources(inbox)
    if not sources:
        return 0
    category = "기타"
    root = os.path.abspath(photos_root()) + os.sep
    for path in sources:
        full = os.path.abspath(path)
        if full.startswith(root):
            category = full[len(root) :].split(os.sep, 1)[0] or category
            break
    dest = os.path.join(published_root(), category)
    moved = _move_sources(inbox, dest)
    if moved:
        print(f"발행한 사진 {moved}장을 published\\{category} 로 옮겼습니다.")
    return moved


def release(inbox):
    """실패가 끝난 사진을 다시 카테고리 폴더로 되돌린다."""
    sources = _sources(inbox)
    if not sources:
        return 0
    category_dir = photos_root()
    for path in sources:
        hold = os.path.dirname(path)
        parent = os.path.dirname(hold)
        if os.path.basename(parent) == ".hold":
            category_dir = os.path.dirname(parent)
            break
    return _move_sources(inbox, category_dir)


def discard(inbox):
    """캡션을 만들기 전에 실패한 작업은 사진을 되돌리고 받은 폴더를 지운다."""
    release(inbox)
    shutil.rmtree(inbox, ignore_errors=True)
