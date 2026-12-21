"""II 화면에서 누르는 폴더발행, 즉시발행, 예약발행."""

from __future__ import annotations

import os
from datetime import datetime, timedelta

import instagram_auto
import instagram_caption
import instagram_categories
import instagram_folder as folders
import instagram_library as library
import instagram_log as publish_log
import instagram_queue as queue
import instagram_rules as rules


def _guard():
    from work import check_stop, wait_if_paused

    check_stop()
    wait_if_paused()


def captions_in(root):
    jobs = folders.discover_jobs(root)
    if not jobs:
        raise RuntimeError("사진이나 메모가 있는 폴더가 없습니다.")
    made = 0
    for job in jobs:
        _guard()
        if job["error"]:
            print(f"건너뜀 {job['name']}: {job['error']}")
            continue
        if not job["images"] and not job["videos"]:
            print(f"건너뜀 {job['name']}: 사진이나 영상이 없습니다.")
            continue
        instagram_caption.write_job_caption(job)
        made += 1
    print(f"폴더발행 캡션 {made}/{len(jobs)}건")
    return made


def _prepared_jobs(root):
    """글과 사진을 미리 넣어 둔 폴더를 그대로 읽는다. 캡션은 다시 쓰지 않는다."""
    found = folders.discover_jobs(root)
    if not found:
        raise RuntimeError("글과 사진이 있는 폴더가 없습니다. 크롬은 열리지 않았습니다.")
    jobs = []
    for job in found:
        _guard()
        if job["published"]:
            print(f"이미 발행함: {job['name']}")
            continue
        if job["error"]:
            raise RuntimeError(f"{job['name']}: {job['error']} 크롬은 열리지 않았습니다.")
        if not job["images"] and not job["videos"]:
            raise RuntimeError(f"{job['name']}: 사진이나 영상이 없습니다. 크롬은 열리지 않았습니다.")
        if not (job.get("caption") or "").strip():
            raise RuntimeError(
                f"{job['name']}: 글 txt 파일이 없습니다. 파일 이름은 아무거나 괜찮고, txt 이면 본문으로 올립니다. "
                "크롬은 열리지 않았습니다."
            )
        jobs.append(job)
    if not jobs:
        raise RuntimeError("새로 올릴 폴더가 없습니다. 이미 발행한 폴더만 있습니다.")
    return jobs


def publish_prepared(root, day_offset=None, spec=None):
    """준비한 폴더를 즉시 올리거나, 고른 날짜로 예약한다."""
    spec = _apply_rules(spec)
    jobs = _prepared_jobs(root)
    if day_offset is None:
        _announce(jobs, None, "준비한 폴더를 바로 올립니다. 폴더의 글은 바꾸지 않습니다.")
        _publish_and_settle(jobs)
        return len(jobs)
    times = rules.plan_times(len(jobs), day_offset, spec)
    queue.enqueue_at([(job["folder"], when) for job, when in zip(jobs, times)])
    _announce(jobs, times, "준비한 폴더를 예약합니다. 폴더의 글은 바꾸지 않습니다.")
    _publish_and_settle(jobs, times)
    return len(jobs)


def _require_auto(topic):
    from ii_ai import cloudflare_ready

    if not cloudflare_ready():
        raise RuntimeError(
            "자동 제작에 쓸 Cloudflare 계정을 읽지 못했습니다. 크롬은 열리지 않습니다."
        )
    if not (topic or "").strip():
        raise RuntimeError("자동 제작에는 위쪽 주제 칸이 필요합니다. 크롬은 열리지 않습니다.")


def _make_auto_folders(topic, count, category):
    category = instagram_categories.normalize(category)
    made = []
    for index in range(1, count + 1):
        _guard()
        made.append(instagram_auto.create_folder(topic, index, category))
        print("")
    print(f"자동 제작 {len(made)}건. 주제 글에 맞춰 사진을 각각 다르게 만들었습니다.")
    return made


def _apply_rules(spec):
    if spec:
        rules.save(spec)
    return rules.load()


def _captions_for(paths):
    jobs = []
    try:
        for path in paths:
            _guard()
            job = folders.load_job(path)
            instagram_caption.write_job_caption(job)
            jobs.append(folders.load_job(path))
    except Exception:
        for path in paths:
            library.discard(path)
        raise
    return jobs


def _category_of(job):
    return ((job.get("memo") or {}).get("category") or "").strip()


def _settle(jobs, error_text="", attempt=1):
    spec = rules.load()
    retry_at = datetime.now() + timedelta(minutes=spec["retry_minutes"])
    failed = []
    for job in jobs:
        folder = job["folder"]
        published = os.path.isfile(os.path.join(folder, folders.PUBLISHED_NAME))
        if published:
            library.archive(folder)
            publish_log.add("성공", folder, _category_of(job), attempt=attempt)
            continue
        if attempt >= publish_log.MAX_ATTEMPTS:
            library.release(folder)
            publish_log.add("중단", folder, _category_of(job), error_text, attempt=attempt)
            print(f"재시도를 멈췄습니다. 사진은 카테고리 폴더로 되돌렸습니다: {job['name']}")
            continue
        publish_log.add(
            "실패",
            folder,
            _category_of(job),
            error_text,
            retry_at=retry_at,
            attempt=attempt,
        )
        failed.append(job["name"])
        print(f"실패 기록. {spec['retry_minutes']}분 뒤 다시 시도합니다: {job['name']}")
    return failed


def _publish_and_settle(jobs, times=None, attempt=1):
    import instagram_chrome

    error_text = ""
    try:
        instagram_chrome.publish_jobs(jobs, times)
    except Exception as error:
        error_text = str(error)
        _settle(jobs, error_text, attempt)
        raise
    _settle(jobs, "", attempt)


def _require_caption():
    from ii_ai import cloudflare_ready

    if not cloudflare_ready():
        raise RuntimeError(
            "사진 캡션에 쓸 Cloudflare 계정을 읽지 못했습니다. 크롬은 열리지 않습니다."
        )


def _staged_posts(category, count, spec):
    pending = library.pending_images(category)
    carousel = spec["carousel"]
    if pending and len(pending) < carousel and not library.pending_videos(category):
        raise RuntimeError(
            f"photos\\{category} 사진이 {len(pending)}장입니다. "
            f"장수를 {len(pending)} 이하로 맞추세요. 크롬은 열리지 않았습니다."
        )
    # 당분간 캡션은 랜덤 이모지라 Cloudflare 검사 안 함
    # if pending and category != "맛집":
    #     _require_caption()
    return library.stage_posts(category, count, carousel)


def _load_made(paths):
    return [folders.load_job(path) for path in paths]


def _announce(jobs, times, note):
    print(note)
    if not times:
        for job in jobs:
            print(f"  즉시  {job['name']}")
        return
    for job, when in zip(jobs, times):
        print(f"  {when:%Y-%m-%d %H:%M}  {job['name']}")
    print("시각을 잡아 두었습니다. 크롬 작업이 끝나야 인스타그램 예약에 들어갑니다.")


def publish_now(topic, auto, category=instagram_categories.DEFAULT_CATEGORY, spec=None):
    spec = _apply_rules(spec)
    if auto:
        _require_auto(topic)
        jobs = _load_made(_make_auto_folders(topic, 1, category))
        _announce(jobs, None, "주제 글로 만든 사진 1장을 바로 올립니다.")
        _publish_and_settle(jobs)
        return
    library.photos_root()
    staged = _staged_posts(category, 1, spec)
    if not staged:
        raise RuntimeError(
            f"photos\\{category} 에 올릴 사진이 없습니다. 크롬은 열리지 않았습니다. "
            "폴더 사진을 넣거나, 자동 제작을 켜고 주제를 적으세요."
        )
    jobs = _captions_for(staged)
    _announce(jobs, None, f"photos\\{category} 사진을 바로 올립니다.")
    _publish_and_settle(jobs)


def schedule(day_offset, count, topic, auto, category=instagram_categories.DEFAULT_CATEGORY, spec=None):
    count = max(1, min(20, int(count)))
    spec = _apply_rules(spec)
    if auto:
        _require_auto(topic)
        jobs = _load_made(_make_auto_folders(topic, count, category))
        times = rules.plan_times(len(jobs), day_offset, spec)
        queue.enqueue_at([(job["folder"], when) for job, when in zip(jobs, times)])
        _announce(jobs, times, "주제 글로 만든 사진을 예약합니다.")
        _publish_and_settle(jobs, times)
        return
    library.photos_root()
    staged = _staged_posts(category, count, spec)
    if not staged:
        raise RuntimeError(
            f"photos\\{category} 에 예약할 사진이 없습니다. 크롬은 열리지 않았습니다. "
            "폴더 사진을 넣거나, 자동 제작을 켜고 주제를 적으세요."
        )
    jobs = _captions_for(staged)
    times = rules.plan_times(len(jobs), day_offset, spec)
    queue.enqueue_at([(job["folder"], when) for job, when in zip(jobs, times)])
    _announce(jobs, times, f"photos\\{category} 사진을 예약합니다.")
    _publish_and_settle(jobs, times)


def has_due_retry():
    return bool(publish_log.due_retries())


def retry_due(ignore_time=False):
    due = publish_log.due_retries(ignore_time=ignore_time)
    if not due:
        print("다시 올릴 실패 글이 없습니다.")
        return 0
    jobs = []
    attempts = {}
    for item in due:
        _guard()
        folder = item["folder"]
        job = folders.load_job(folder)
        if job.get("published") or job.get("error") or not job.get("caption"):
            continue
        jobs.append(job)
        attempts[folder] = int(item.get("attempt") or 1) + 1
    if not jobs:
        print("다시 올릴 실패 글이 없습니다.")
        return 0
    dated = []
    times = []
    rest = []
    for job in jobs:
        when = queue.waiting_when(job["folder"])
        if when is not None:
            dated.append(job)
            times.append(when)
        else:
            rest.append(job)
    print(f"실패한 발행 {len(jobs)}건을 다시 시도합니다.")
    attempt = max(attempts.values()) if attempts else 1
    if dated:
        _publish_and_settle(dated, times, attempt)
    if rest:
        _publish_and_settle(rest, None, attempt)
    return len(jobs)
