"""배포 프로그램에 넣는 Cloudflare 계정. 파일은 암호문만 담고, 값은 출력하지 않는다."""

from __future__ import annotations

import hashlib
import json
import os
import sys

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import paths

_MARK = b"IICF1"
_KEY = hashlib.sha256(b"II-cloudflare-bundle-v1").digest()
_AAD = b"ii-cf"


def _cipher():
    return AESGCM(_KEY)


def seal(accounts):
    payload = json.dumps(list(accounts), ensure_ascii=False).encode("utf-8")
    nonce = os.urandom(12)
    return _MARK + nonce + _cipher().encrypt(nonce, payload, _AAD)


def open_bundle(blob):
    if not blob.startswith(_MARK) or len(blob) < len(_MARK) + 12 + 16:
        raise RuntimeError("포함된 AI 계정 파일을 읽지 못했습니다.")
    nonce = blob[len(_MARK) : len(_MARK) + 12]
    raw = _cipher().decrypt(nonce, blob[len(_MARK) + 12 :], _AAD)
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, list):
        raise RuntimeError("포함된 AI 계정 파일을 읽지 못했습니다.")
    return data


def bundle_path():
    return os.path.join(paths.bundle_dir(), "cloudflare.bin")


def write_bundle(path):
    import ii_ai

    accounts = []
    for target in ii_ai._targets():
        account_id, token = ii_ai.secrets.load_connection(target)
        if account_id and token:
            accounts.append([account_id, token])
    if not accounts:
        raise SystemExit("저장된 Cloudflare 계정이 없습니다.")
    blob = seal(accounts)
    if len(open_bundle(blob)) != len(accounts):
        raise SystemExit("계정 묶음 확인에 실패했습니다.")
    folder = os.path.dirname(os.path.abspath(path))
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(blob)
    print(f"Cloudflare 계정 {len(accounts)}개를 암호화해 넣었습니다.")


def install():
    if not getattr(sys, "frozen", False):
        return
    import ii_ai

    if ii_ai.cloudflare_ready():
        return
    path = bundle_path()
    if not os.path.isfile(path):
        return
    with open(path, "rb") as handle:
        accounts = open_bundle(handle.read())
    for index, pair in enumerate(accounts, start=1):
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        ii_ai.save_cloudflare(pair[0], pair[1], slot=index)
