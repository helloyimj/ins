"""인스타그램 토큰을 윈도우 자격 증명 관리자에만 둔다.

값은 로그, 예외 문장, 설정 파일에 남기지 않는다.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

_TARGET = "II-Instagram"
_CRED_TYPE_GENERIC = 1
_CRED_PERSIST_LOCAL_MACHINE = 2


class _FILETIME(ctypes.Structure):
    _fields_ = (
        ("dwLowDateTime", wintypes.DWORD),
        ("dwHighDateTime", wintypes.DWORD),
    )


class _CREDENTIAL(ctypes.Structure):
    _fields_ = (
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", _FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_char)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    )


_advapi = ctypes.WinDLL("advapi32", use_last_error=True)
_CredWrite = _advapi.CredWriteW
_CredWrite.argtypes = (ctypes.POINTER(_CREDENTIAL), wintypes.DWORD)
_CredWrite.restype = wintypes.BOOL
_CredRead = _advapi.CredReadW
_CredRead.argtypes = (
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.POINTER(ctypes.POINTER(_CREDENTIAL)),
)
_CredRead.restype = wintypes.BOOL
_CredFree = _advapi.CredFree
_CredFree.argtypes = (ctypes.c_void_p,)
_CredFree.restype = None
_CredDelete = _advapi.CredDeleteW
_CredDelete.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD)
_CredDelete.restype = wintypes.BOOL


def _win_error():
    code = ctypes.get_last_error()
    return ctypes.WinError(code)


def save_connection(ig_user_id, access_token, target=_TARGET):
    """사용자 ID와 토큰을 자격 증명 한 칸에 저장한다."""
    user_id = (ig_user_id or "").strip()
    token = (access_token or "").strip()
    if not user_id or not token:
        raise RuntimeError("인스타그램 사용자 ID와 토큰을 모두 입력하세요.")
    blob = token.encode("utf-8")
    buffer = ctypes.create_string_buffer(blob)
    cred = _CREDENTIAL()
    cred.Type = _CRED_TYPE_GENERIC
    cred.TargetName = target
    cred.CredentialBlobSize = len(blob)
    cred.CredentialBlob = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))
    cred.Persist = _CRED_PERSIST_LOCAL_MACHINE
    cred.UserName = user_id
    cred.Comment = "II feed publisher"
    if not _CredWrite(ctypes.byref(cred), 0):
        raise RuntimeError("자격 증명 관리자에 저장하지 못했습니다.")


def load_connection(target=_TARGET):
    """(ig_user_id, access_token). 없으면 빈 문자열 둘."""
    pointer = ctypes.POINTER(_CREDENTIAL)()
    ok = _CredRead(target, _CRED_TYPE_GENERIC, 0, ctypes.byref(pointer))
    if not ok:
        code = ctypes.get_last_error()
        if code == 1168:  # ERROR_NOT_FOUND
            return "", ""
        raise RuntimeError("자격 증명 관리자를 읽지 못했습니다.")
    try:
        cred = pointer.contents
        user_id = cred.UserName or ""
        size = int(cred.CredentialBlobSize or 0)
        token = ""
        if size and cred.CredentialBlob:
            token = ctypes.string_at(cred.CredentialBlob, size).decode("utf-8", errors="strict")
        return user_id, token
    finally:
        _CredFree(pointer)


def credential_written(target=_TARGET):
    """자격 증명을 저장한 시각. 토큰 값은 돌려주지 않는다."""
    from datetime import datetime, timedelta

    pointer = ctypes.POINTER(_CREDENTIAL)()
    ok = _CredRead(target, _CRED_TYPE_GENERIC, 0, ctypes.byref(pointer))
    if not ok:
        return None
    try:
        written = pointer.contents.LastWritten
        ticks = (int(written.dwHighDateTime) << 32) | int(written.dwLowDateTime)
        if ticks <= 0:
            return None
        return datetime(1601, 1, 1) + timedelta(microseconds=ticks // 10)
    finally:
        _CredFree(pointer)


def connected(target=_TARGET):
    user_id, token = load_connection(target)
    return bool(user_id and token)


def clear_connection(target=_TARGET):
    if not _CredDelete(target, _CRED_TYPE_GENERIC, 0):
        code = ctypes.get_last_error()
        if code == 1168:
            return
        raise RuntimeError("자격 증명 관리자에서 지우지 못했습니다.")


def redact(text, secret):
    """로그에 토큰이 섞이면 지운다."""
    raw = "" if text is None else str(text)
    hidden = (secret or "").strip()
    if hidden:
        raw = raw.replace(hidden, "[숨김]")
    return raw
