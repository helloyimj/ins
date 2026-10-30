"""공식 게시 API로 피드를 올린다.

예약 시각은 인스타그램에 미리 넣지 않는다. 시각이 되면 이 모듈이 즉시 발행을 호출한다.
아이디와 비밀번호는 받지 않는다.
"""

from __future__ import annotations

import os
import time

import requests

import instagram_bgm
import instagram_folder as folders
import instagram_queue as queue
import instagram_secrets as secrets

GRAPH = "https://graph.facebook.com/v21.0"
_IMAGE_READY = {"FINISHED", "PUBLISHED"}


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def _raise_api(response, token, what):
    body = secrets.redact(getattr(response, "text", "")[:300], token)
    if response.status_code in (401, 403) or '"code":190' in body or "OAuth" in body:
        raise RuntimeError(f"{what} 인증 실패. 연결 화면에서 토큰을 다시 저장하세요.")
    raise RuntimeError(f"{what} 실패 ({response.status_code}). {body}")


def _connection():
    user_id, token = secrets.load_connection()
    if not user_id or not token:
        raise RuntimeError("연결 필요. II 화면의 연결에서 사용자 ID와 토큰을 저장하세요.")
    return user_id, token


def verify_connection():
    """토큰이 통하는지 확인한다. 토큰 값은 출력하지 않는다."""
    user_id, token = _connection()
    response = requests.get(
        f"{GRAPH}/{user_id}",
        headers=_headers(token),
        params={"fields": "id,username"},
        timeout=30,
    )
    if response.status_code >= 400:
        _raise_api(response, token, "연결 확인")
    name = ""
    try:
        name = (response.json() or {}).get("username") or ""
    except Exception:
        name = ""
    print("연결됨" + (f" · {name}" if name else ""))
    return name


def _jpeg_bytes(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".jpg", ".jpeg"):
        with open(path, "rb") as file:
            return file.read()
    try:
        from PIL import Image
    except ImportError as error:
        raise RuntimeError("png, webp 는 Pillow 가 필요합니다. jpg 로 넣어 주세요.") from error
    image = Image.open(path).convert("RGB")
    import io

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90)
    return buffer.getvalue()


def _create_resumable(user_id, token, fields):
    response = requests.post(
        f"{GRAPH}/{user_id}/media",
        headers=_headers(token),
        data=fields,
        timeout=60,
    )
    if response.status_code >= 400:
        _raise_api(response, token, "미디어 준비")
    payload = response.json()
    container_id = str(payload.get("id") or "")
    uri = payload.get("uri") or ""
    if not container_id:
        raise RuntimeError("미디어 준비 응답에 번호가 없습니다.")
    return container_id, uri


def _upload_bytes(uri, token, payload):
    if not uri:
        raise RuntimeError("업로드 주소가 없습니다. 공식 API가 파일 업로드를 거절했습니다.")
    response = requests.post(
        uri,
        headers={
            "Authorization": f"OAuth {token}",
            "offset": "0",
            "file_size": str(len(payload)),
            "Content-Type": "application/octet-stream",
        },
        data=payload,
        timeout=180,
    )
    if response.status_code >= 400:
        _raise_api(response, token, "파일 업로드")


def _wait_container(container_id, token, attempts=40):
    for _ in range(attempts):
        response = requests.get(
            f"{GRAPH}/{container_id}",
            headers=_headers(token),
            params={"fields": "status_code,status"},
            timeout=30,
        )
        if response.status_code >= 400:
            _raise_api(response, token, "처리 확인")
        payload = response.json() or {}
        status = str(payload.get("status_code") or "")
        if status in _IMAGE_READY:
            return
        if status == "ERROR":
            detail = secrets.redact(str(payload.get("status") or ""), token)
            raise RuntimeError(f"인스타그램이 미디어를 거절했습니다. {detail}")
        if status == "EXPIRED":
            raise RuntimeError("미디어 준비 시간이 지났습니다. 다시 발행하세요.")
        time.sleep(3)
    raise RuntimeError("미디어 처리가 끝나기 전에 시간이 초과되었습니다.")


def _publish_container(user_id, token, container_id):
    response = requests.post(
        f"{GRAPH}/{user_id}/media_publish",
        headers=_headers(token),
        data={"creation_id": container_id},
        timeout=60,
    )
    if response.status_code >= 400:
        _raise_api(response, token, "발행")
    media_id = str((response.json() or {}).get("id") or "")
    if not media_id:
        raise RuntimeError("발행 응답에 게시물 번호가 없습니다.")
    return media_id


def _upload_image(user_id, token, path, caption="", carousel_item=False):
    fields = {"upload_type": "resumable"}
    if carousel_item:
        fields["is_carousel_item"] = "true"
    else:
        fields["caption"] = caption
    container_id, uri = _create_resumable(user_id, token, fields)
    _upload_bytes(uri, token, _jpeg_bytes(path))
    _wait_container(container_id, token, attempts=20)
    return container_id


def _upload_video(user_id, token, path, caption):
    fields = {
        "upload_type": "resumable",
        "media_type": "REELS",
        "share_to_feed": "true",
        "caption": caption,
    }
    container_id, uri = _create_resumable(user_id, token, fields)
    with open(path, "rb") as file:
        payload = file.read()
    _upload_bytes(uri, token, payload)
    _wait_container(container_id, token, attempts=60)
    return container_id


def _upload_carousel(user_id, token, paths, caption):
    children = []
    for path in paths[: folders.MAX_IMAGES]:
        children.append(_upload_image(user_id, token, path, carousel_item=True))
    response = requests.post(
        f"{GRAPH}/{user_id}/media",
        headers=_headers(token),
        data={
            "media_type": "CAROUSEL",
            "children": ",".join(children),
            "caption": caption,
        },
        timeout=60,
    )
    if response.status_code >= 400:
        _raise_api(response, token, "캐러셀 준비")
    container_id = str((response.json() or {}).get("id") or "")
    if not container_id:
        raise RuntimeError("캐러셀 준비에 실패했습니다.")
    _wait_container(container_id, token, attempts=30)
    return container_id


def publish_folder(folder):
    """캡션이 있는 폴더 하나를 지금 올린다."""
    from work import wait_if_paused

    wait_if_paused()
    job = folders.load_job(folder)
    if job["error"]:
        raise RuntimeError(f"{job['name']}: {job['error']}")
    if job["published"]:
        print(f"이미 발행함: {job['name']}")
        return ""
    if not job["caption"]:
        raise RuntimeError(f"{job['name']}: caption.txt 가 없습니다. 폴더발행을 먼저 하세요.")
    _place, caption = folders.split_location(job["caption"])
    if not caption:
        raise RuntimeError(f"{job['name']}: 캡션이 비어 있습니다.")
    user_id, token = _connection()
    print(f"발행: {job['name']} ({job['kind']})")
    if job["videos"]:
        video = job["videos"][0]
        if job["bgm"]:
            video = instagram_bgm.apply_bgm(video, job["bgm"])
        container = _upload_video(user_id, token, video, caption)
    elif len(job["images"]) == 1:
        container = _upload_image(user_id, token, job["images"][0], caption)
    elif job["images"]:
        container = _upload_carousel(user_id, token, job["images"], caption)
    else:
        raise RuntimeError(f"{job['name']}: 사진이나 영상이 없습니다.")
    media_id = _publish_container(user_id, token, container)
    folders.mark_published(job["folder"], job["kind"], True)
    queue.mark(job["folder"], "done")
    print(f"발행 완료: {job['name']}")
    return media_id


def publish_due():
    """예약 시각이 지난 폴더만 올린다."""
    from work import check_stop, wait_if_paused

    folders_due = queue.due_folders()
    if not folders_due:
        print("지금 올릴 예약이 없습니다.")
        return 0
    done = 0
    for folder in folders_due:
        check_stop()
        wait_if_paused()
        try:
            publish_folder(folder)
            done += 1
        except Exception as error:
            queue.mark(folder, "failed")
            print(f"예약 발행 실패: {os.path.basename(folder)} / {error}")
    print(f"예약 발행 {done}/{len(folders_due)}건")
    return done
