"""캡션과 사진 생성. 토큰은 자격 증명 관리자에만 둔다."""

from __future__ import annotations

import base64
import re

import requests

import instagram_secrets as secrets

CF_TARGET = "II-Cloudflare"
TEXT_MODEL = "@cf/qwen/qwen3-30b-a3b-fp8"
FLUX_MODEL = "@cf/black-forest-labs/flux-1-schnell"
_EXTRA_SLOTS = 5
_exhausted_ids = set()


def _targets():
    names = [CF_TARGET]
    names.extend(f"{CF_TARGET}-{index}" for index in range(2, _EXTRA_SLOTS + 1))
    return names


def save_cloudflare(account_id, token, slot=1):
    target = CF_TARGET if int(slot) <= 1 else f"{CF_TARGET}-{int(slot)}"
    secrets.save_connection(account_id, token, target=target)


def cloudflare_ready():
    return any(secrets.connected(target) for target in _targets())


def clear_cloudflare():
    for target in _targets():
        if secrets.connected(target):
            secrets.clear_connection(target)


def _accounts():
    found = []
    for target in _targets():
        account_id, token = secrets.load_connection(target)
        if account_id and token:
            found.append((account_id, token))
    if not found:
        raise RuntimeError("AI 설정에서 Cloudflare 계정 ID와 토큰을 저장하세요.")
    return found


def _headers(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _fail(response, token, what):
    body = secrets.redact(getattr(response, "text", "")[:240], token)
    raise RuntimeError(f"{what} 실패 ({response.status_code}). {body}")


def _limited(response, token):
    if response is None:
        return False
    body = secrets.redact(getattr(response, "text", "")[:400], token).lower()
    if any(word in body for word in ("neurons", "daily free allocation", "quota", "rate limit", "1015")):
        return True
    return response.status_code in (429, 503)


def _quota_message():
    return (
        "저장된 Cloudflare 계정이 모두 오늘 무료 한도(10,000 뉴런)에 걸렸습니다. "
        "같은 계정의 다른 토큰으로는 한도가 늘지 않습니다."
    )


def _post(account_id, token, path, payload, timeout):
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}{path}"
    return requests.post(url, headers=_headers(token), json=payload, timeout=timeout)


def _call(path, payload, timeout, what):
    accounts = _accounts()
    if accounts and all(account_id in _exhausted_ids for account_id, _token in accounts):
        raise RuntimeError(_quota_message())
    last = None
    last_token = ""
    for index, (account_id, token) in enumerate(accounts):
        if account_id in _exhausted_ids:
            continue
        response = _post(account_id, token, path, payload, timeout)
        last, last_token = response, token
        if _limited(response, token):
            _exhausted_ids.add(account_id)
            more = any(other_id not in _exhausted_ids for other_id, _other in accounts[index + 1 :])
            if more:
                print(f"Cloudflare 계정 {index + 1}/{len(accounts)} 한도. 다음 계정으로 넘깁니다.")
                continue
            raise RuntimeError(_quota_message())
        if response.status_code >= 400:
            _fail(response, token, what)
        return response, token
    if last is not None and _limited(last, last_token):
        raise RuntimeError(_quota_message())
    _fail(last, last_token, what)


def generate_text(prompt, system=None, max_tokens=None):
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    response, token = _call(
        "/ai/v1/chat/completions",
        {
            "model": TEXT_MODEL,
            "messages": messages,
            "temperature": 0.7,
            "max_tokens": int(max_tokens or 4096),
        },
        120,
        "캡션 작성",
    )
    payload = response.json()
    if isinstance(payload, dict) and payload.get("success") is False:
        raise RuntimeError("캡션 작성에 실패했습니다.")
    result = payload.get("result", payload) if isinstance(payload, dict) else payload
    choices = []
    if isinstance(result, dict):
        choices = result.get("choices") or []
    if choices:
        message = (choices[0] or {}).get("message") or {}
        text = message.get("content") or ""
        if text.strip():
            return text
    if isinstance(result, dict) and result.get("response"):
        return str(result["response"])
    raise RuntimeError("캡션 응답이 비어 있습니다.")


def _decode_flux(response, token):
    content_type = (response.headers.get("content-type") or "").lower()
    raw = response.content or b""
    if "image/" in content_type and len(raw) > 2000:
        return raw
    payload = response.json()
    if isinstance(payload, dict) and payload.get("success") is False:
        detail = secrets.redact(str(payload.get("errors") or ""), token)
        raise RuntimeError(f"사진 생성 실패. {detail}")
    result = payload.get("result", payload) if isinstance(payload, dict) else payload
    image_b64 = None
    if isinstance(result, dict):
        image_b64 = result.get("image") or result.get("b64_json")
    elif isinstance(result, str):
        image_b64 = result
    if not image_b64:
        raise RuntimeError("사진 응답에 이미지가 없습니다.")
    if image_b64.strip().startswith("data:") and "," in image_b64[:80]:
        image_b64 = image_b64.split(",", 1)[1]
    data = base64.b64decode(image_b64)
    if len(data) < 2000:
        raise RuntimeError("만들어진 사진이 너무 작습니다.")
    return data


def generate_image(prompt, steps=None, seed=None):
    text = re.sub(r"\s+", " ", (prompt or "").strip())
    if not text:
        raise RuntimeError("사진 설명이 비어 있습니다.")
    payload = {"prompt": text[:2048], "steps": 4}
    if seed is not None:
        payload["seed"] = int(seed)
    response, token = _call(
        f"/ai/run/{FLUX_MODEL}",
        payload,
        180,
        "사진 생성",
    )
    return _decode_flux(response, token)
