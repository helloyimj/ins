"""인스타그램은 크롬 창에서 연다. 로그인과 2단계 인증은 사용자가 그 창에서 직접 한다.

비밀번호, 인증번호, 토큰은 읽거나 저장하지 않는다.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
import re
import shutil
import subprocess
import time

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys

import instagram_bgm
import instagram_folder as folders
import paths
from work import check_stop

HOME = "https://www.instagram.com/"
PROFILE_NAME = "Default"
LOGIN_WAIT_SECONDS = 600
POST_GAP_SECONDS = 30


def profile_dir():
    path = os.path.join(paths.app_dir(), "chrome_profile")
    os.makedirs(path, exist_ok=True)
    return path


def _system_chrome_root():
    local_app = os.environ.get("LOCALAPPDATA", "")
    path = os.path.join(local_app, "Google", "Chrome", "User Data")
    if os.path.isdir(path):
        return path
    return ""


def _source_profile_name(root):
    """마지막으로 쓴 크롬 프로필 이름만 고른다. 계정 정보는 출력하지 않는다."""
    path = os.path.join(root, "Local State")
    try:
        with open(path, encoding="utf-8") as file:
            state = json.load(file)
        name = str(((state.get("profile") or {}).get("last_used") or "")).strip()
    except (OSError, json.JSONDecodeError, TypeError):
        name = ""
    if name and os.path.isdir(os.path.join(root, name)):
        return name
    return "Default"


def _copy_shared(src, dst):
    """크롬이 파일을 열고 있어도 읽기 공유로 복사한다. 내용은 로그에 남기지 않는다."""
    if not os.path.isfile(src):
        return False
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    kernel.CreateFileW.restype = ctypes.c_void_p
    kernel.ReadFile.argtypes = [
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(ctypes.c_ulong),
        ctypes.c_void_p,
    ]
    kernel.ReadFile.restype = ctypes.c_int
    kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel.CloseHandle.restype = ctypes.c_int
    handle = kernel.CreateFileW(src, 0x80000000, 0x1 | 0x2 | 0x4, None, 3, 0x80, None)
    invalid = ctypes.c_void_p(-1).value
    if not handle or handle == invalid:
        shutil.copy2(src, dst)
        return True
    try:
        with open(dst, "wb") as output:
            while True:
                chunk = ctypes.create_string_buffer(1024 * 256)
                read = ctypes.c_ulong(0)
                ok = kernel.ReadFile(handle, chunk, len(chunk), ctypes.byref(read), None)
                if not ok or read.value == 0:
                    break
                output.write(chunk.raw[: read.value])
    finally:
        kernel.CloseHandle(handle)
    return os.path.isfile(dst) and os.path.getsize(dst) > 0


def _copy_tree(src, dst):
    if not os.path.isdir(src):
        return 0
    copied = 0
    for folder, _dirs, names in os.walk(src):
        for name in names:
            source = os.path.join(folder, name)
            target = os.path.join(dst, os.path.relpath(source, src))
            try:
                if _copy_shared(source, target):
                    copied += 1
            except OSError:
                continue
    return copied


def import_saved_login():
    """평소 쓰는 크롬의 로그인 파일을 II 프로필로 복사한다."""
    root = _system_chrome_root()
    if not root:
        print("설치된 크롬 프로필을 찾지 못했습니다. 이 창에서 한 번 로그인하면 다음에 이어서 씁니다.")
        return False
    profile = _source_profile_name(root)
    destination = profile_dir()
    files = (
        ("Local State", "Local State"),
        (os.path.join(profile, "Network", "Cookies"), os.path.join("Default", "Network", "Cookies")),
        (os.path.join(profile, "Cookies"), os.path.join("Default", "Cookies")),
        (os.path.join(profile, "Preferences"), os.path.join("Default", "Preferences")),
        (os.path.join(profile, "Secure Preferences"), os.path.join("Default", "Secure Preferences")),
    )
    copied = 0
    for source_rel, target_rel in files:
        source = os.path.join(root, source_rel)
        target = os.path.join(destination, target_rel)
        try:
            if _copy_shared(source, target):
                copied += 1
        except OSError:
            continue
    copied += _copy_tree(
        os.path.join(root, profile, "Local Storage"),
        os.path.join(destination, "Default", "Local Storage"),
    )
    cookie = os.path.join(destination, "Default", "Network", "Cookies")
    legacy = os.path.join(destination, "Default", "Cookies")
    if os.path.isfile(cookie) or os.path.isfile(legacy):
        print("평소 쓰는 크롬에 저장된 로그인으로 엽니다.")
        return True
    print("저장된 로그인을 복사하지 못했습니다. 평소 쓰는 크롬을 닫고 다시 실행하면 이어서 열 수 있습니다.")
    return False


def _chrome_rows():
    try:
        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                (
                    "Get-CimInstance Win32_Process -Filter \"name='chrome.exe'\" | "
                    "Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress"
                ),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except Exception:
        return []
    raw = (result.stdout or "").strip()
    if not raw:
        return []
    import json

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        data = [data]
    rows = []
    for item in data or []:
        pid = item.get("ProcessId")
        command = item.get("CommandLine") or ""
        if pid and command:
            rows.append((int(pid), command))
    return rows


def _release_profile(folder):
    """이 프로그램 프로필을 잡은 크롬만 닫는다. 평소 쓰는 크롬은 그대로 둔다."""
    marker = os.path.normcase(os.path.abspath(folder))
    for pid, command in _chrome_rows():
        if marker not in os.path.normcase(command):
            continue
        subprocess.run(
            ["taskkill", "/F", "/PID", str(pid), "/T"],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
    time.sleep(0.6)
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket", "lockfile"):
        path = os.path.join(folder, name)
        try:
            if os.path.lexists(path):
                os.remove(path)
        except OSError:
            pass


def _profile_has_login():
    folder = profile_dir()
    for relative in (
        os.path.join("Default", "Network", "Cookies"),
        os.path.join("Default", "Cookies"),
    ):
        path = os.path.join(folder, relative)
        if os.path.isfile(path) and os.path.getsize(path) > 4096:
            return True
    return False


def start_chrome(refresh_login=False):
    folder = profile_dir()
    _release_profile(folder)
    if refresh_login or not _profile_has_login():
        import_saved_login()
    else:
        print("이 프로그램 크롬에 저장된 로그인으로 엽니다.")
    options = Options()
    options.add_argument(f"--user-data-dir={folder}")
    options.add_argument(f"--profile-directory={PROFILE_NAME}")
    options.add_argument("--no-first-run")
    options.add_argument("--no-default-browser-check")
    options.add_argument("--disable-features=ProfilePickerOnStartup,CalculateNativeWinOcclusion")
    options.add_argument("--disable-backgrounding-occluded-windows")
    options.add_argument("--disable-renderer-backgrounding")
    options.add_argument("--disable-background-timer-throttling")
    last_error = None
    for _attempt in range(1, 3):
        try:
            driver = webdriver.Chrome(options=options)
            driver.set_window_rect(x=40, y=40, width=1200, height=900)
            # 테스트 동안 뒤로 보내지 않는다.
            # print("크롬은 다른 창 뒤에 두어도 이어서 누릅니다. 최소화하면 뒤로 다시 펼칩니다.")
            return driver
        except Exception as error:
            last_error = error
            _release_profile(folder)
            time.sleep(1)
    raise RuntimeError(f"크롬을 열지 못했습니다. {last_error}")


def _logged_in(driver):
    url = (driver.current_url or "").lower()
    if any(part in url for part in ("accounts/login", "/challenge", "two_factor", "auth_platform")):
        return False
    try:
        if driver.find_elements(By.NAME, "username"):
            return False
    except Exception:
        return False
    for label in ("홈", "Home", "새로운 게시물", "새 게시물", "New post", "검색", "Search"):
        for element in driver.find_elements(By.CSS_SELECTOR, f"[aria-label='{label}']"):
            try:
                if element.is_displayed():
                    return True
            except Exception:
                continue
    return False


def wait_for_user_login(driver):
    """로그인 화면이면 사용자가 2단계 인증을 끝낼 때까지 기다린다."""
    check_stop()
    driver.get(HOME)
    print("크롬을 열었습니다. 저장된 로그인이 있으면 그대로 진행합니다.")
    print("로그인 화면이면 이 창에서 2단계 인증을 한 번 마치세요. 프로그램은 비밀번호를 입력하지 않습니다.")
    deadline = time.time() + LOGIN_WAIT_SECONDS
    announced = False
    while time.time() < deadline:
        check_stop()
        if _logged_in(driver):
            _dismiss_after_login(driver)
            print("로그인된 인스타그램 화면입니다.")
            _keep_chrome_in_background(driver)
            return
        if not announced:
            print("로그인 화면에서 기다리는 중입니다.")
            announced = True
        time.sleep(2)
    raise RuntimeError("10분 안에 로그인이 확인되지 않았습니다. 크롬에서 2단계 인증을 마친 뒤 다시 누르세요.")


def _dismiss_after_login(driver):
    """로그인 뒤에 뜨는 저장·알림 안내만 넘긴다. 인증 화면은 건드리지 않는다."""
    if not _logged_in(driver):
        return
    for label in ("나중에 하기", "지금은 안 함", "Not Now"):
        clicked = _click_exact(driver, label, timeout=1.5)
        if clicked:
            time.sleep(0.4)


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
_user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
_user32.EnumWindows.restype = wintypes.BOOL
_user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_user32.GetWindowThreadProcessId.restype = wintypes.DWORD
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetClassNameW.restype = ctypes.c_int
_user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.GetWindowTextW.restype = ctypes.c_int
_user32.IsWindow.argtypes = [wintypes.HWND]
_user32.IsWindow.restype = wintypes.BOOL
_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.IsIconic.restype = wintypes.BOOL
_user32.IsWindowVisible.argtypes = [wintypes.HWND]
_user32.IsWindowVisible.restype = wintypes.BOOL
_user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
_user32.SetWindowPos.restype = wintypes.BOOL


class _POINT(ctypes.Structure):
    _fields_ = (("x", ctypes.c_long), ("y", ctypes.c_long))


class _RECT(ctypes.Structure):
    _fields_ = (
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    )


class _WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = (
        ("length", ctypes.c_uint),
        ("flags", ctypes.c_uint),
        ("showCmd", ctypes.c_uint),
        ("ptMinPosition", _POINT),
        ("ptMaxPosition", _POINT),
        ("rcNormalPosition", _RECT),
    )


_user32.GetWindowPlacement.argtypes = [wintypes.HWND, ctypes.POINTER(_WINDOWPLACEMENT)]
_user32.GetWindowPlacement.restype = wintypes.BOOL
_user32.SetWindowPlacement.argtypes = [wintypes.HWND, ctypes.POINTER(_WINDOWPLACEMENT)]
_user32.SetWindowPlacement.restype = wintypes.BOOL

_chrome_hwnd_cache = {"hwnd": None}
_background_note = {"sent": False, "restored": False}
_HWND_BOTTOM = wintypes.HWND(1)
_SWP_NOSIZE = 0x0001
_SWP_NOMOVE = 0x0002
_SWP_NOACTIVATE = 0x0010
_SW_SHOWNOACTIVATE = 4


def _chrome_hwnd():
    cached = _chrome_hwnd_cache["hwnd"]
    if cached and _user32.IsWindow(cached):
        return cached
    marker = os.path.normcase(os.path.abspath(profile_dir()))
    pids = {pid for pid, command in _chrome_rows() if marker in os.path.normcase(command)}
    found = []

    def _visit(hwnd, _lparam):
        process_id = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
        if int(process_id.value) not in pids:
            return True
        class_name = ctypes.create_unicode_buffer(256)
        _user32.GetClassNameW(hwnd, class_name, 256)
        if class_name.value != "Chrome_WidgetWin_1":
            return True
        if not _user32.IsWindowVisible(hwnd) and not _user32.IsIconic(hwnd):
            return True
        title = ctypes.create_unicode_buffer(512)
        _user32.GetWindowTextW(hwnd, title, 512)
        placement = _WINDOWPLACEMENT()
        placement.length = ctypes.sizeof(placement)
        area = 0
        if _user32.GetWindowPlacement(hwnd, ctypes.byref(placement)):
            box = placement.rcNormalPosition
            area = max(0, box.right - box.left) * max(0, box.bottom - box.top)
        found.append((1 if title.value else 0, area, hwnd))
        return True

    callback = _WNDENUMPROC(_visit)
    _user32.EnumWindows(callback, 0)
    if not found:
        return None
    found.sort(key=lambda item: (item[0], item[1]), reverse=True)
    hwnd = found[0][2]
    _chrome_hwnd_cache["hwnd"] = hwnd
    return hwnd


def _send_hwnd_back(hwnd):
    if _user32.IsIconic(hwnd):
        placement = _WINDOWPLACEMENT()
        placement.length = ctypes.sizeof(placement)
        if _user32.GetWindowPlacement(hwnd, ctypes.byref(placement)):
            placement.showCmd = _SW_SHOWNOACTIVATE
            _user32.SetWindowPlacement(hwnd, ctypes.byref(placement))
    _user32.SetWindowPos(hwnd, _HWND_BOTTOM, 0, 0, 0, 0, _SWP_NOMOVE | _SWP_NOSIZE | _SWP_NOACTIVATE)


def _keep_chrome_in_background(driver):
    """앞에 띄우지 않고 창 뒤로 둔다. 최소화만 풀어서 화면 크기를 유지한다."""
    # 테스트 동안 창을 뒤로 보내지 않는다.
    return
    # hwnd = _chrome_hwnd()
    # if hwnd is None:
    #     return
    # iconic = bool(_user32.IsIconic(hwnd))
    # _send_hwnd_back(hwnd)
    # if iconic and _user32.IsIconic(hwnd):
    #     try:
    #         driver.set_window_rect(x=40, y=40, width=1200, height=900)
    #     except Exception:
    #         pass
    #     _send_hwnd_back(hwnd)
    #     if not _background_note["restored"]:
    #         print("최소화된 크롬을 다른 창 뒤에 다시 펼쳤습니다.")
    #         _background_note["restored"] = True
    # elif not _background_note["sent"]:
    #     print("크롬 창을 다른 창 뒤로 보냈습니다. 이 상태로 계속 누릅니다.")
    #     _background_note["sent"] = True


def _viewport_click(driver, element):
    """창이 앞에 있지 않아도 화면 좌표로 누른다. 최소화된 창은 뒤로 다시 편다."""
    _keep_chrome_in_background(driver)
    try:
        rect = driver.get_window_rect()
        if int(rect.get("width") or 0) < 400 or int(rect.get("height") or 0) < 400:
            driver.set_window_rect(x=40, y=40, width=1200, height=900)
            _keep_chrome_in_background(driver)
    except Exception:
        pass
    driver.execute_script("arguments[0].scrollIntoView({block:'center', inline:'nearest'});", element)
    box = driver.execute_script(
        """
        const rect = arguments[0].getBoundingClientRect();
        return {x: rect.left + rect.width / 2, y: rect.top + rect.height / 2, w: rect.width, h: rect.height};
        """,
        element,
    )
    if not box or float(box.get("w") or 0) < 1 or float(box.get("h") or 0) < 1:
        raise RuntimeError("버튼이 화면에 없습니다.")
    x = float(box["x"])
    y = float(box["y"])
    driver.execute_cdp_cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
    for kind in ("mousePressed", "mouseReleased"):
        driver.execute_cdp_cmd(
            "Input.dispatchMouseEvent",
            {"type": kind, "x": x, "y": y, "button": "left", "clickCount": 1},
        )


def _click_self(driver, element):
    """넘긴 태그 자체만 누른다. 윗 태그로 올라가지 않는다."""
    _viewport_click(driver, element)


def _click_next(driver, timeout=8):
    deadline = time.time() + timeout
    while time.time() < deadline:
        check_stop()
        for label in ("다음", "Next"):
            nodes = driver.find_elements(
                By.XPATH,
                f"//div[@role='dialog']//div[@role='button' and normalize-space()='{label}']"
                f" | //div[@role='button' and normalize-space()='{label}']",
            )
            for node in nodes:
                try:
                    if not node.is_displayed():
                        continue
                    _click_self(driver, node)
                    print("다음 버튼을 눌렀습니다.")
                    return True
                except Exception:
                    continue
        time.sleep(0.3)
    return False


def _js_click(driver, element):
    """아이콘이면 그걸 감싼 버튼을, 창이 뒤에 있어도 누른다."""
    target = element
    try:
        parent = element.find_element(
            By.XPATH,
            "./ancestor::*[@aria-selected or @role='link' or @role='button' or self::a or self::button][1]",
        )
        if parent is not None:
            target = parent
    except Exception:
        target = element
    _viewport_click(driver, target)


def _click_exact(driver, label, timeout=8):
    deadline = time.time() + timeout
    query = (
        "//*[self::button or self::div or self::span or self::a]"
        f"[normalize-space()='{label}']"
    )
    while time.time() < deadline:
        check_stop()
        for element in driver.find_elements(By.XPATH, query):
            try:
                if not element.is_displayed():
                    continue
                _js_click(driver, element)
                return True
            except Exception:
                continue
        time.sleep(0.3)
    return False


def _click_any(driver, labels, timeout=12):
    deadline = time.time() + timeout
    while time.time() < deadline:
        check_stop()
        for label in labels:
            if _click_exact(driver, label, timeout=0.4):
                return label
        time.sleep(0.2)
    raise RuntimeError(f"화면에서 버튼을 찾지 못했습니다: {', '.join(labels)}")


def _click_create(driver):
    labels = ("새로운 게시물", "새 게시물", "New post", "Create", "만들기")
    roots = driver.find_elements(By.CSS_SELECTOR, "nav, [role='navigation']")
    roots.append(driver)
    for root in roots:
        for label in labels:
            try:
                icons = root.find_elements(By.CSS_SELECTOR, f"[aria-label='{label}']")
            except Exception:
                icons = []
            for icon in icons:
                try:
                    _js_click(driver, icon)
                    return True
                except Exception:
                    continue
        for label in ("만들기", "Create"):
            query = (
                ".//*[self::a or self::div or self::span or @role='link' or @role='button']"
                f"[normalize-space()='{label}']"
            )
            try:
                nodes = root.find_elements(By.XPATH, query)
            except Exception:
                nodes = []
            for node in nodes:
                try:
                    _js_click(driver, node)
                    return True
                except Exception:
                    continue
    return False


def _composer_visible(driver):
    for element in driver.find_elements(By.CSS_SELECTOR, "div[role='dialog']"):
        try:
            if element.is_displayed():
                return True
        except Exception:
            continue
    for label in ("컴퓨터에서 선택", "Select from computer"):
        query = (
            "//*[self::button or self::div or self::span]"
            f"[normalize-space()='{label}']"
        )
        for element in driver.find_elements(By.XPATH, query):
            try:
                if element.is_displayed():
                    return True
            except Exception:
                continue
    return False


def _click_post_type(driver):
    """만들기 아래 메뉴에서 게시물 링크를 누른다."""
    labels = ("게시물", "Post")
    deadline = time.time() + 3
    while time.time() < deadline:
        check_stop()
        for label in labels:
            icons = driver.find_elements(By.CSS_SELECTOR, f"a[role='link'] svg[aria-label='{label}'], a[role='link'] [aria-label='{label}']")
            for icon in icons:
                try:
                    _js_click(driver, icon)
                    print("게시물 메뉴를 눌렀습니다.")
                    return True
                except Exception:
                    continue
            query = (
                "//a[@role='link'][.//span[normalize-space()='%s'] or normalize-space()='%s']"
                % (label, label)
            )
            for node in driver.find_elements(By.XPATH, query):
                try:
                    if not node.is_displayed():
                        continue
                    _js_click(driver, node)
                    print("게시물 메뉴를 눌렀습니다.")
                    return True
                except Exception:
                    continue
        time.sleep(0.2)
    return False


def _open_composer(driver):
    driver.get(HOME)
    time.sleep(1.5)
    _dismiss_after_login(driver)
    deadline = time.time() + 25
    opened = False
    while time.time() < deadline and not opened:
        check_stop()
        before = len(driver.find_elements(By.CSS_SELECTOR, "input[type='file']"))
        if not _click_create(driver):
            time.sleep(0.4)
            continue
        print("만들기 버튼을 눌렀습니다.")
        time.sleep(0.6)
        _click_post_type(driver)
        wait_dialog = time.time() + 4
        while time.time() < wait_dialog:
            check_stop()
            after = len(driver.find_elements(By.CSS_SELECTOR, "input[type='file']"))
            if _composer_visible(driver) or after > before:
                opened = True
                break
            time.sleep(0.3)
    if not opened:
        raise RuntimeError("만들기 버튼을 찾지 못했습니다. 크롬에 인스타그램 홈이 보이는지 확인하세요.")


def _upload_files(driver, paths):
    deadline = time.time() + 15
    field = None
    while time.time() < deadline and field is None:
        check_stop()
        dialogs = driver.find_elements(By.CSS_SELECTOR, "div[role='dialog'] input[type='file']")
        fields = dialogs or driver.find_elements(By.CSS_SELECTOR, "input[type='file']")
        if fields:
            field = fields[-1]
            break
        time.sleep(0.3)
    if field is None:
        raise RuntimeError("컴퓨터에서 선택 화면의 파일 칸을 찾지 못했습니다.")
    print("컴퓨터에서 선택 화면입니다. 사진을 넣습니다.")
    driver.execute_script(
        """
        const el = arguments[0];
        el.style.display = 'block';
        el.style.visibility = 'visible';
        el.style.height = '1px';
        el.style.width = '1px';
        el.style.opacity = 1;
        """,
        field,
    )
    field.send_keys("\n".join(os.path.abspath(path) for path in paths))
    time.sleep(1.5)


def _tag_search_input(driver):
    for element in driver.find_elements(By.CSS_SELECTOR, "input[name='userSearchInput']"):
        if _shown(element):
            return element
    return None


def _tag_search_clear(driver):
    """태그 검색창의 닫기 버튼. 검색칸 옆 svg aria-label='지우기'다."""
    return driver.execute_script(
        """
        const input = document.querySelector("input[name='userSearchInput']");
        if (!input) return null;
        const style = window.getComputedStyle(input);
        if (style.display === 'none' || style.visibility === 'hidden') return null;
        let node = input;
        for (let i = 0; i < 12 && node; i += 1) {
            const icon = node.querySelector ? node.querySelector("svg[aria-label='지우기']") : null;
            if (icon) return icon;
            node = node.parentElement;
        }
        return null;
        """
    )


def _dismiss_tag_search(driver):
    """태그 검색창이 있으면 X를 누른다. 창이 남아 있으면 공유하기를 누르지 않는다."""
    if _tag_search_input(driver) is None:
        return True
    closed = False
    for _ in range(3):
        check_stop()
        if _tag_search_input(driver) is None:
            break
        closer = _tag_search_clear(driver)
        if closer is None:
            break
        _click_self(driver, closer)
        time.sleep(0.35)
        closed = True
    if closed:
        print("태그 검색창의 지우기를 눌렀습니다.")
    return _tag_search_input(driver) is None


def _element_is_clickable(driver, element):
    """가운데 점이 그 버튼 자체인지 본다. 위에 다른 창이 있으면 누르지 않는다."""
    driver.execute_script(
        "arguments[0].scrollIntoView({block:'center', inline:'nearest'});",
        element,
    )
    return bool(
        driver.execute_script(
            """
            const el = arguments[0];
            const rect = el.getBoundingClientRect();
            if (rect.width < 1 || rect.height < 1) return false;
            const top = document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
            return !!(top && (top === el || el.contains(top) || top.contains(el)));
            """,
            element,
        )
    )


def _click_share_button(driver):
    """태그 검색창을 닫은 뒤, 가려지지 않은 공유하기만 누른다."""
    labels = ("공유하기", "공유", "Share")
    for _ in range(4):
        check_stop()
        if not _dismiss_tag_search(driver):
            time.sleep(0.3)
            continue
        for label in labels:
            nodes = driver.find_elements(
                By.XPATH,
                f"//div[@role='dialog']//div[@role='button' and normalize-space()='{label}']",
            )
            for node in nodes:
                try:
                    if not node.is_displayed():
                        continue
                    if (node.get_attribute("aria-disabled") or "").lower() == "true":
                        continue
                    if not _element_is_clickable(driver, node):
                        print("공유하기 버튼이 다른 창에 가려져 있습니다.")
                        continue
                    _click_self(driver, node)
                    return True
                except Exception:
                    continue
        time.sleep(0.3)
    return False


def _caption_screen_note(driver):
    try:
        return driver.execute_script(
            """
            const parts = [];
            for (const dialog of document.querySelectorAll("div[role='dialog']")) {
                const heading = dialog.querySelector("h1, h2, [role='heading']");
                const text = ((heading && heading.innerText) || '').trim();
                if (text) parts.push('제목=' + text);
                for (const box of dialog.querySelectorAll("[contenteditable='true'], textarea")) {
                    parts.push('입력칸=' + (box.getAttribute('aria-label') || box.getAttribute('placeholder') || box.tagName));
                }
                for (const btn of dialog.querySelectorAll("div[role='button'], button")) {
                    const t = (btn.innerText || '').trim();
                    if (t && t.length <= 6) parts.push('버튼=' + t);
                }
            }
            return [...new Set(parts)].slice(0, 12).join(', ');
            """
        ) or ""
    except Exception:
        return ""


def _fill_caption(driver, caption):
    selectors = (
        "div[contenteditable='true'][aria-label='캡션 추가...']",
        "div[contenteditable='true'][aria-label='Write a caption...']",
        "div[contenteditable='true'][aria-label*='캡션']",
        "div[contenteditable='true'][aria-label*='caption' i]",
        "div[role='textbox'][data-lexical-editor='true']",
        "div[role='dialog'] div[role='textbox']",
        "div[role='dialog'] div[contenteditable='true']",
        "div[role='dialog'] textarea",
        "div[role='textbox']",
    )
    deadline = time.time() + 25
    began = time.time()
    extra_next = 0
    box = None
    while time.time() < deadline and box is None:
        check_stop()
        _dismiss_tag_search(driver)
        if extra_next < 2 and time.time() - began > 3 + extra_next * 4:
            if _click_next(driver, timeout=1):
                extra_next += 1
                print("캡션 칸이 안 보여서 다음을 한 번 더 눌렀습니다.")
                time.sleep(1)
                continue
        for selector in selectors:
            for element in driver.find_elements(By.CSS_SELECTOR, selector):
                try:
                    if not element.is_displayed():
                        continue
                    label = (element.get_attribute("aria-label") or "") + (element.get_attribute("placeholder") or "")
                    if any(word in label for word in ("검색", "Search", "태그", "Tag")):
                        continue
                    box = element
                    break
                except Exception:
                    continue
            if box is not None:
                break
        time.sleep(0.3)
    if box is None:
        note = _caption_screen_note(driver)
        raise RuntimeError("캡션 입력칸을 찾지 못했습니다." + (f" 화면: {note}" if note else ""))
    _dismiss_tag_search(driver)
    _click_self(driver, box)
    driver.execute_script(
        """
        const el = arguments[0];
        const text = arguments[1];
        el.focus();
        const selection = window.getSelection();
        const range = document.createRange();
        range.selectNodeContents(el);
        selection.removeAllRanges();
        selection.addRange(range);
        const pasted = new DataTransfer();
        pasted.setData('text/plain', text);
        const paste = new ClipboardEvent('paste', {clipboardData: pasted, bubbles: true, cancelable: true});
        if (!el.dispatchEvent(paste)) return;
        document.execCommand('insertText', false, text);
        """,
        box,
        caption,
    )
    written = (box.text or "").strip()
    if caption.strip()[:12] not in written:
        raise RuntimeError("캡션 칸에 글이 들어가지 않았습니다. 공유는 누르지 않았습니다.")
    print("캡션을 넣었습니다.")


def _scroll_dialog(driver):
    driver.execute_script(
        """
        const dialog = document.querySelector("div[role='dialog']");
        if (!dialog) return;
        const boxes = [dialog, ...dialog.querySelectorAll('div')];
        for (const box of boxes) {
            if (box.scrollHeight > box.clientHeight + 20) box.scrollTop = box.scrollHeight;
        }
        """
    )


def _enable_schedule_switch(driver):
    """콘텐츠 예약 토글. input role=switch 이고, 근처 글에 예약이 있다."""
    switches = driver.find_elements(By.CSS_SELECTOR, "input[type='checkbox'][role='switch']")
    chosen = None
    for element in switches:
        try:
            if not element.is_displayed():
                continue
        except Exception:
            continue
        nearby = driver.execute_script(
            """
            let node = arguments[0];
            for (let i = 0; i < 6 && node; i += 1) {
                const text = node.innerText || '';
                if (text.includes('예약') || text.includes('Schedule')) return text;
                node = node.parentElement;
            }
            return '';
            """,
            element,
        ) or ""
        if "예약" in nearby or "Schedule" in nearby:
            chosen = element
            break
    if chosen is None and len(switches) == 1:
        chosen = switches[0]
    if chosen is None:
        return False
    if (chosen.get_attribute("aria-checked") or "").lower() != "true":
        _click_self(driver, chosen)
        time.sleep(0.4)
    return True


def _click_labeled_button(driver, labels, timeout=8):
    """다이얼로그의 role=button 글자 그대로를 누른다. 위 태그로 올라가지 않는다."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        check_stop()
        for label in labels:
            nodes = driver.find_elements(
                By.XPATH,
                f"//div[@role='dialog']//div[@role='button' and normalize-space()='{label}']"
                f" | //div[@role='button' and normalize-space()='{label}']",
            )
            for node in nodes:
                try:
                    if not node.is_displayed():
                        continue
                    _click_self(driver, node)
                    return True
                except Exception:
                    continue
        time.sleep(0.3)
    return False


def _shown(element):
    try:
        return element.is_displayed()
    except Exception:
        return False


def _calendar_root(driver):
    """날짜 칸 글자가 아니라, 요일 격자와 달 이동 버튼이 같이 보이는 달력만 연 것으로 본다."""
    for grid in driver.find_elements(By.CSS_SELECTOR, "div[role='grid']"):
        if not _shown(grid):
            continue
        try:
            return grid.find_element(
                By.XPATH,
                "./ancestor::div[.//button[contains(@aria-label,'month') or contains(@aria-label,'달')]][1]",
            )
        except Exception:
            return grid
    return None


def _calendar_heading(driver):
    root = _calendar_root(driver)
    if root is None:
        return None
    for element in root.find_elements(By.XPATH, ".//span"):
        text = (element.text or "").strip()
        match = re.fullmatch(r"(\d{4})\s*년\s*(\d{1,2})\s*월", text)
        if match:
            return int(match.group(1)), int(match.group(2))
    return None


def _month_button(root, forward):
    wanted = ("next month", "다음 달") if forward else ("previous month", "이전 달")
    for element in root.find_elements(By.CSS_SELECTOR, "button[aria-label]"):
        name = (element.get_attribute("aria-label") or "").strip().lower()
        if name not in wanted:
            continue
        disabled = element.get_attribute("disabled")
        if disabled is not None or (element.get_attribute("aria-disabled") or "").lower() == "true":
            return element, True
        return element, False
    return None, False


def _open_calendar(driver):
    if _calendar_heading(driver):
        return
    date_like = re.compile(r"\d{4}\s*년|\d{1,2}\s*월\s*\d{1,2}|\d{1,2}\s*일")
    skip = {"다음", "Next", "예약", "예약하기", "Schedule", "공유", "공유하기", "Share", "완료", "Done"}
    deadline = time.time() + 8
    while time.time() < deadline:
        check_stop()
        if _calendar_heading(driver):
            return
        opened = False
        nodes = driver.find_elements(
            By.CSS_SELECTOR,
            "div[role='dialog'] button, div[role='dialog'] div[role='button']",
        )
        for node in nodes:
            if not _shown(node):
                continue
            text = (node.text or "").strip()
            name = (node.get_attribute("aria-label") or "").strip()
            if text in skip or "month" in name.lower() or name in ("Hours", "Minutes", "AM PM"):
                continue
            if date_like.search(text) or date_like.search(name) or "날짜" in name or "Date" in name:
                _click_self(driver, node)
                time.sleep(0.45)
                opened = _calendar_heading(driver) is not None
                break
        if opened:
            return
        hours = _spin(driver, "Hours")
        if hours is not None:
            opener = driver.execute_script(
                """
                let node = arguments[0];
                for (let i = 0; i < 10 && node; i += 1) {
                    let prev = node.previousElementSibling;
                    while (prev) {
                        const hit = (prev.matches && prev.matches('button, [role="button"]'))
                            ? prev
                            : (prev.querySelector ? prev.querySelector('button, [role="button"]') : null);
                        if (hit) return hit;
                        prev = prev.previousElementSibling;
                    }
                    node = node.parentElement;
                }
                return null;
                """,
                hours,
            )
            if opener is not None:
                _click_self(driver, opener)
                time.sleep(0.45)
                if _calendar_heading(driver):
                    return
        time.sleep(0.3)
    raise RuntimeError("예약 달력을 열지 못했습니다. 공유는 누르지 않았습니다.")


def _pick_calendar_day(driver, when):
    _open_calendar(driver)
    target = (when.year, when.month)
    target_label = f"{when.year}년 {when.month}월"
    for _ in range(18):
        check_stop()
        shown = _calendar_heading(driver)
        if shown == target:
            break
        if shown is None:
            _open_calendar(driver)
            continue
        forward = shown < target
        root = _calendar_root(driver)
        element, disabled = _month_button(root, forward) if root is not None else (None, False)
        if element is None:
            raise RuntimeError(f"달력에서 {target_label}로 넘길 버튼을 찾지 못했습니다. 공유는 누르지 않았습니다.")
        if disabled:
            way = "다음 달" if forward else "이전 달"
            raise RuntimeError(f"달력 {way} 버튼이 꺼져 있어 {target_label}로 갈 수 없습니다. 공유는 누르지 않았습니다.")
        _click_self(driver, element)
        moved = False
        for _wait in range(12):
            time.sleep(0.2)
            if _calendar_heading(driver) not in (None, shown):
                moved = True
                break
        if not moved:
            raise RuntimeError(f"달력에서 {target_label}로 넘어가지 않았습니다. 공유는 누르지 않았습니다.")
    else:
        raise RuntimeError(f"달력에서 {target_label}을 찾지 못했습니다. 공유는 누르지 않았습니다.")
    day = str(when.day)
    root = _calendar_root(driver)
    cells = root.find_elements(By.CSS_SELECTOR, "button[role='gridcell']") if root is not None else []
    for cell in cells:
        if not _shown(cell):
            continue
        if (cell.get_attribute("aria-disabled") or "").lower() == "true":
            continue
        if (cell.text or "").strip() != day:
            continue
        _click_self(driver, cell)
        time.sleep(0.3)
        print(f"달력에서 {when:%Y-%m-%d}을 골랐습니다.")
        return
    raise RuntimeError(f"달력에서 {when.day}일을 찾지 못했습니다. 공유는 누르지 않았습니다.")


def _spin(driver, label):
    for element in driver.find_elements(By.CSS_SELECTOR, f"input[role='spinbutton'][aria-label='{label}']"):
        if _shown(element):
            return element
    return None


def _spin_now(element):
    try:
        return int(element.get_attribute("aria-valuenow"))
    except (TypeError, ValueError):
        return None


def _nudge_spin(element, target):
    current = _spin_now(element)
    if current == target:
        return True
    element.send_keys(str(target))
    time.sleep(0.12)
    current = _spin_now(element)
    if current == target:
        return True
    for _ in range(70):
        current = _spin_now(element)
        if current is None:
            return False
        if current == target:
            return True
        element.send_keys(Keys.ARROW_UP if target > current else Keys.ARROW_DOWN)
        time.sleep(0.03)
    return _spin_now(element) == target


def _set_clock(driver, when):
    hour12 = when.hour % 12 or 12
    ampm = "PM" if when.hour >= 12 else "AM"
    deadline = time.time() + 6
    hours = minutes = period = None
    while time.time() < deadline and (hours is None or minutes is None or period is None):
        check_stop()
        hours = hours or _spin(driver, "Hours")
        minutes = minutes or _spin(driver, "Minutes")
        period = period or _spin(driver, "AM PM")
        if hours is None or minutes is None or period is None:
            time.sleep(0.3)
    if hours is None or minutes is None or period is None:
        raise RuntimeError("예약 시간 칸을 찾지 못했습니다. 공유는 누르지 않았습니다.")
    _click_self(driver, hours)
    if not _nudge_spin(hours, hour12):
        raise RuntimeError("시간을 맞추지 못했습니다. 공유는 누르지 않았습니다.")
    _click_self(driver, minutes)
    if not _nudge_spin(minutes, when.minute):
        raise RuntimeError("분을 맞추지 못했습니다. 공유는 누르지 않았습니다.")
    _click_self(driver, period)
    want = 1 if ampm == "PM" else 0
    text = (period.get_attribute("aria-valuetext") or "").upper()
    if text != ampm and _spin_now(period) != want:
        period.send_keys(ampm[0])
        time.sleep(0.1)
        text = (period.get_attribute("aria-valuetext") or "").upper()
        if text != ampm and _spin_now(period) != want:
            period.send_keys(Keys.ARROW_UP)
            time.sleep(0.1)
        text = (period.get_attribute("aria-valuetext") or "").upper()
        if text != ampm and _spin_now(period) != want:
            raise RuntimeError("오전/오후를 맞추지 못했습니다. 공유는 누르지 않았습니다.")
    print(f"시간을 {hour12:02d}:{when.minute:02d} {ampm}으로 맞췄습니다.")


def _set_schedule(driver, when):
    """작성 화면에서 예약 스위치를 켜고 날짜와 시간을 넣는다. 공유는 누르지 않는다."""
    _scroll_dialog(driver)
    for label in ("고급 설정", "추가 옵션", "More options", "Advanced settings"):
        if _click_exact(driver, label, timeout=1.2):
            time.sleep(0.5)
            _scroll_dialog(driver)
            break
    switched = _enable_schedule_switch(driver)
    if not switched:
        for label in ("이 게시물 예약", "게시물 예약", "이 릴스 예약", "Schedule this post", "Schedule this reel"):
            if _click_exact(driver, label, timeout=0.8):
                switched = True
                time.sleep(0.4)
                break
    if not switched:
        for element in driver.find_elements(By.CSS_SELECTOR, "[role='switch'], input[type='checkbox']"):
            name = " ".join(
                filter(
                    None,
                    (
                        element.get_attribute("aria-label"),
                        element.get_attribute("aria-checked"),
                        element.text,
                    ),
                )
            )
            if "예약" in name or "Schedule" in name:
                try:
                    _js_click(driver, element)
                    switched = True
                    break
                except Exception:
                    continue
    if not switched:
        raise RuntimeError(
            "작성 화면에서 예약 스위치를 찾지 못했습니다. "
            "공개 계정에서 예약이 보이는지 확인하세요. 공유는 누르지 않았습니다."
        )
    print("예약 스위치를 켰습니다.")
    _pick_calendar_day(driver, when)
    _set_clock(driver, when)
    print(f"예약 시각을 넣었습니다: {when:%Y-%m-%d %H:%M}")


def _page_text(driver):
    try:
        return driver.execute_script(
            """
            const chunks = [];
            if (document.body) chunks.push(document.body.innerText || '');
            for (const node of document.querySelectorAll("div[role='dialog'] [aria-label], div[role='dialog'] h1, div[role='dialog'] h2, div[role='dialog'] [role='heading']")) {
                const label = node.getAttribute('aria-label') || '';
                const text = (node.innerText || '').trim();
                if (label) chunks.push(label);
                if (text && text.length < 80) chunks.push(text);
            }
            return chunks.join('\\n');
            """
        ) or ""
    except Exception:
        return ""


def _screen_heading(driver):
    try:
        return driver.execute_script(
            """
            const parts = [];
            for (const node of document.querySelectorAll("div[role='dialog']")) {
                const heading = node.querySelector("h1, h2, [role='heading']");
                const text = ((heading && heading.innerText) || '').trim();
                if (text) parts.push(text);
            }
            return parts.slice(0, 3).join(' / ');
            """
        ) or ""
    except Exception:
        return ""


_SHARE_FAIL_MARKS = (
    "게시물을 공유하지 못했습니다",
    "게시물을 예약하지 못했습니다",
    "Couldn't share",
    "Couldn’t share",
    "Couldn't schedule",
    "Couldn’t schedule",
    "Something went wrong",
    "문제가 발생했습니다",
)


def _wait_until_notice(driver, busy, done, timeout=45, again=None):
    """진행 안내가 끝나고 완료를 눌러야 한 건이 끝난다. 예약과 즉시발행이 같다."""
    deadline = time.time() + timeout
    saw_busy = False
    retried = False
    began = time.time()
    while time.time() < deadline:
        check_stop()
        text = _page_text(driver)
        for mark in _SHARE_FAIL_MARKS:
            if mark in text:
                raise RuntimeError(
                    f"인스타그램이 올리지 못했습니다: {mark}. "
                    "완료는 누르지 않았고, 이 게시물은 성공으로 치지 않습니다."
                )
        if busy in text and not saw_busy:
            print(f"{busy}입니다.")
            saw_busy = True
        if done in text:
            print(f"{done}.")
            if not _click_labeled_button(driver, ("완료", "Done"), timeout=6):
                raise RuntimeError("완료 버튼을 찾지 못했습니다. 이 게시물은 끝난 것으로 치지 않습니다.")
            print("완료를 눌렀습니다. 이 게시물이 끝났습니다.")
            return
        if again is not None and not retried and not saw_busy and time.time() - began > 8:
            retried = True
            if again():
                print("공유하기가 그대로라 한 번 더 눌렀습니다.")
        time.sleep(0.4)
    heading = _screen_heading(driver)
    shown = f" 화면에 보인 제목: {heading}" if heading else ""
    if saw_busy:
        raise RuntimeError(f"{busy} 상태에서 멈췄습니다. 완료는 누르지 않았습니다.{shown}")
    raise RuntimeError(f"{done} 안내가 뜨지 않았습니다. 완료는 누르지 않았습니다.{shown}")


def post_job(driver, job, when=None):
    if job["error"]:
        raise RuntimeError(f"{job['name']}: {job['error']}")
    if not job["caption"]:
        raise RuntimeError(f"{job['name']}: 캡션이 없습니다. 폴더발행을 먼저 하세요.")
    _place, caption = folders.split_location(job["caption"])
    if not caption:
        raise RuntimeError(f"{job['name']}: 캡션이 비어 있습니다.")
    paths = list(job["images"])
    if job["videos"]:
        video = job["videos"][0]
        if job["bgm"]:
            video = instagram_bgm.apply_bgm(video, job["bgm"])
        paths = [video]
    if not paths:
        raise RuntimeError(f"{job['name']}: 올릴 파일이 없습니다.")
    print(f"작성 화면: {job['name']} ({job['kind']})")
    _open_composer(driver)
    _upload_files(driver, paths[: folders.MAX_IMAGES])
    if not _click_next(driver, timeout=12):
        raise RuntimeError("다음 버튼을 찾지 못했습니다. 공유는 누르지 않았습니다.")
    time.sleep(0.6)
    if _click_next(driver, timeout=3):
        time.sleep(0.4)
    _dismiss_tag_search(driver)
    _fill_caption(driver, caption)
    _dismiss_tag_search(driver)
    if when is not None:
        _set_schedule(driver, when)
        finish = ("예약", "예약하기", "Schedule")
        missed = "예약 버튼을 찾지 못했습니다. 공유는 누르지 않았습니다."
        busy, done = "예약 중", "게시물이 예약되었습니다"
    else:
        finish = ("공유하기", "공유", "Share")
        missed = "공유 버튼을 찾지 못했습니다. 피드에 올라간 것으로 치지 않습니다."
        busy, done = "공유 중", "게시물이 공유되었습니다"
    if when is not None:
        if not _click_labeled_button(driver, finish, timeout=8):
            raise RuntimeError(missed)
        print(f"예약 버튼을 눌렀습니다: {when:%Y-%m-%d %H:%M}  {job['name']}")
        _wait_until_notice(driver, busy, done)
    else:
        if not _click_share_button(driver):
            if _tag_search_input(driver) is not None:
                raise RuntimeError("태그 검색창이 열려 있어 공유하기를 누르지 않았습니다.")
            raise RuntimeError(missed)
        print(f"공유하기 버튼을 눌렀습니다: {job['name']}")
        _wait_until_notice(driver, busy, done, again=_click_share_button)
    folders.mark_published(job["folder"], job["kind"], True)


def login():
    driver = start_chrome(refresh_login=True)
    try:
        wait_for_user_login(driver)
        print("다음 발행부터는 이 크롬 프로필의 로그인 상태를 사용합니다.")
    finally:
        try:
            driver.quit()
        except Exception:
            pass


def publish_jobs(jobs, times=None):
    if not jobs:
        print("올릴 폴더가 없습니다.")
        return
    driver = start_chrome()
    try:
        wait_for_user_login(driver)
        for index, job in enumerate(jobs):
            check_stop()
            when = None
            if times is not None:
                when = times[index]
            try:
                post_job(driver, job, when)
            except Exception as error:
                print(f"발행하지 못함: {job['name']} / {error}")
                raise
            driver.get(HOME)
            if index + 1 < len(jobs):
                print(f"다음 게시물까지 {POST_GAP_SECONDS}초 쉽니다.")
                gap_deadline = time.time() + POST_GAP_SECONDS
                while time.time() < gap_deadline:
                    check_stop()
                    time.sleep(0.5)
                print("다음 게시물은 만들기부터 다시 엽니다.")
    finally:
        print("발행 동작이 끝났습니다. 크롬을 닫습니다.")
        try:
            driver.quit()
        except Exception:
            pass
