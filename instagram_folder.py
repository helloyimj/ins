"""ig_inbox 폴더를 피드 작업으로 읽는다. 네트워크를 호출하지 않는다."""

from __future__ import annotations

import os
import re

import paths

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")
VIDEO_EXTS = (".mp4",)
MEMO_NAMES = ("memo.txt", "메모.txt")
PUBLISHED_NAME = "published.txt"
MAX_IMAGES = 20

_MEMO_KEYS = (
    ("종류", "kind"),
    ("카테고리", "category"),
    ("이름", "name"),
    ("여행지", "name"),
    ("지역·브랜드", "place"),
    ("지역", "place"),
    ("브랜드", "place"),
    ("계절/시간대", "season"),
    ("계절", "season"),
    ("시간대", "season"),
    ("가게명", "name"),
    ("메뉴", "menu"),
    ("메뉴명", "menu"),
    ("음식 특징", "detail"),
    ("음식특징", "detail"),
    ("가게 특색", "feature"),
    ("특색", "feature"),
    ("메모", "memo"),
    ("체험", "experience"),
    ("태그계정", "mention"),
    ("해시태그", "hashtags"),
)


def inbox_root():
    path = os.path.join(paths.app_dir(), "ig_inbox")
    os.makedirs(path, exist_ok=True)
    return path


def _read_text(path):
    raw = None
    for encoding in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
        try:
            with open(path, encoding=encoding) as file:
                raw = file.read()
            break
        except UnicodeDecodeError:
            continue
    if raw is None:
        with open(path, encoding="utf-8", errors="replace") as file:
            raw = file.read()
    return raw.replace("\r\n", "\n").replace("\r", "\n").strip()


def _find_named(folder, names):
    for name in names:
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            return path
    return ""


_SKIP_TEXT = {"memo.txt", "메모.txt", "published.txt", "sources.txt"}


def _caption_files(folder):
    """메모·기록용 txt 를 빼고, 이름이 어떤 txt 든 글 파일로 본다."""
    found = []
    for name in sorted(os.listdir(folder)):
        if name.startswith("."):
            continue
        if name.lower() in _SKIP_TEXT:
            continue
        path = os.path.join(folder, name)
        if os.path.isfile(path) and os.path.splitext(name)[1].lower() == ".txt":
            found.append(path)
    return found


def parse_memo(text):
    """종류·이름·메모 줄을 딕셔너리로 나눈다. 형식이 아니면 본문 전체를 메모로 둔다."""
    fields = {
        "kind": "",
        "category": "",
        "name": "",
        "place": "",
        "season": "",
        "menu": "",
        "detail": "",
        "feature": "",
        "memo": "",
        "experience": "",
        "mention": "",
        "hashtags": "",
    }
    body = (text or "").strip()
    if not body:
        return fields
    matched = False
    memo_lines = []
    current = None
    for line in body.splitlines():
        stripped = line.strip()
        key = None
        value = ""
        if ":" in stripped or "：" in stripped:
            label, value = re.split(r"[:：]", stripped, maxsplit=1)
            label = label.strip()
            value = value.strip()
            for candidate, field in _MEMO_KEYS:
                if label == candidate:
                    key = field
                    break
        if key:
            matched = True
            current = key
            if key == "place" and fields["place"] and value:
                fields["place"] = f"{fields['place']} {value}".strip()
            else:
                fields[key] = value
            continue
        if current == "memo":
            memo_lines.append(line.rstrip())
        elif not matched:
            memo_lines.append(line.rstrip())
    if memo_lines:
        extra = "\n".join(memo_lines).strip()
        fields["memo"] = "\n".join(part for part in (fields["memo"], extra) if part).strip()
    if not matched:
        fields["memo"] = body
    mention = fields["mention"].strip()
    if mention and not mention.startswith("@"):
        fields["mention"] = "@" + mention
    return fields


def memo_prompt(fields, folder_name):
    """캡션 모델에 넘길 입력 문장. 비밀 필드는 없다."""
    name = fields.get("name") or folder_name
    lines = [
        f"종류: {fields.get('kind') or ''}",
        f"이름: {name}",
        f"지역·브랜드: {fields.get('place') or ''}",
        f"메모: {fields.get('memo') or ''}",
        f"체험: {fields.get('experience') or ''}",
        f"태그계정: {fields.get('mention') or ''}",
        f"해시태그: {fields.get('hashtags') or ''}",
    ]
    return "\n".join(lines)


def _list_media(folder):
    images = []
    videos = []
    bgm = ""
    for name in sorted(os.listdir(folder)):
        if name.startswith(".") or name == "video_original.mp4":
            continue
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            continue
        ext = os.path.splitext(name)[1].lower()
        if ext in IMAGE_EXTS:
            images.append(os.path.abspath(path))
        elif ext in VIDEO_EXTS:
            videos.append(os.path.abspath(path))
        elif name.lower() == "bgm.mp3":
            bgm = os.path.abspath(path)
    return images, videos, bgm


def split_location(caption):
    """첫 줄이 [위치] 이면 장소 이름과 나머지 캡션을 나눈다."""
    text = (caption or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return "", ""
    lines = text.splitlines()
    first = lines[0].strip()
    if first.startswith("[위치]"):
        place = first.replace("[위치]", "", 1).strip()
        body = "\n".join(lines[1:]).strip()
        return place, body
    return "", text


def load_job(folder):
    folder = os.path.abspath(folder)
    memo_path = _find_named(folder, MEMO_NAMES)
    memo = parse_memo(_read_text(memo_path) if memo_path else "")
    caption_files = _caption_files(folder)
    caption_path = caption_files[0] if caption_files else ""
    caption_parts = []
    for path in caption_files:
        text = _read_text(path)
        if text:
            caption_parts.append(text)
    caption = "\n\n".join(caption_parts).strip()
    images, videos, bgm = _list_media(folder)
    error = ""
    if images and videos:
        error = "사진과 영상이 함께 있습니다."
    elif len(videos) > 1:
        error = "영상은 폴더에 하나만 둡니다."
    elif len(images) > MAX_IMAGES:
        error = f"사진은 {MAX_IMAGES}장까지입니다."
    kind = "없음"
    if error:
        kind = "오류"
    elif videos:
        kind = "영상"
    elif len(images) > 1:
        kind = "캐러셀"
    elif images:
        kind = "사진"
    published = os.path.isfile(os.path.join(folder, PUBLISHED_NAME))
    return {
        "folder": folder,
        "name": os.path.basename(folder),
        "memo_path": memo_path,
        "memo": memo,
        "caption_path": caption_path,
        "caption": caption,
        "images": images,
        "videos": videos,
        "bgm": bgm,
        "kind": kind,
        "error": error,
        "published": published,
    }


def discover_jobs(root=None):
    root = os.path.abspath(root or inbox_root())
    if not os.path.isdir(root):
        raise RuntimeError(f"폴더가 없습니다: {root}")
    jobs = []
    children = []
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name)
        if os.path.isdir(path) and not name.startswith("."):
            children.append(path)
    if children:
        for path in children:
            jobs.append(load_job(path))
        return jobs
    own = load_job(root)
    if own["images"] or own["videos"] or own["memo_path"] or own["caption_path"]:
        jobs.append(own)
    return jobs


def ready_jobs(root=None):
    """캡션이 있고, 미디어가 있고, 아직 발행 전인 작업."""
    found = []
    for job in discover_jobs(root):
        if job["published"] or job["error"] or not job["caption"]:
            continue
        if not job["images"] and not job["videos"]:
            continue
        found.append(job)
    return found


def write_caption(folder, text):
    path = os.path.join(folder, "caption.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write((text or "").strip() + "\n")
    return path


def write_memo(folder, fields):
    lines = [
        f"종류: {fields.get('kind') or ''}",
        f"카테고리: {fields.get('category') or ''}",
        f"이름: {fields.get('name') or ''}",
        f"지역·브랜드: {fields.get('place') or ''}",
        f"계절/시간대: {fields.get('season') or ''}",
        f"메뉴: {fields.get('menu') or ''}",
        f"음식 특징: {fields.get('detail') or ''}",
        f"가게 특색: {fields.get('feature') or ''}",
        f"메모: {fields.get('memo') or ''}",
        f"체험: {fields.get('experience') or ''}",
        f"태그계정: {fields.get('mention') or ''}",
        f"해시태그: {fields.get('hashtags') or ''}",
        "",
    ]
    path = os.path.join(folder, "memo.txt")
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(lines))
    return path


def mark_published(folder, kind, ok, note=""):
    path = os.path.join(folder, PUBLISHED_NAME)
    status = "성공" if ok else "실패"
    line = f"{_now()}\t{kind}\t{status}"
    if note:
        line += f"\t{note}"
    with open(path, "w", encoding="utf-8", newline="\n") as file:
        file.write(line + "\n")
    return path


def _now():
    from datetime import datetime

    return datetime.now().replace(microsecond=0).isoformat(sep=" ")
