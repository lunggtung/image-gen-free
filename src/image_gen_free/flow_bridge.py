"""Cầu nối sinh ảnh miễn phí qua Google Flow (Chrome CDP + Playwright) cho plugin image-gen-free."""

from __future__ import annotations

import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

FLOW_URL = "https://flow.google.com/"
DEFAULT_PROJECT_URL = os.environ.get("FLOW_PROJECT_URL", "").strip()
CDP_PORT = int(
    os.environ.get(
        "IMAGE_GEN_FREE_CDP_PORT",
        os.environ.get("ASSETSTUDIO_CDP_PORT", os.environ.get("FLOW_MCP_CDP_PORT", "9333")),
    )
)
PLUGIN_HOME = Path(
    os.environ.get("IMAGE_GEN_FREE_HOME", Path.home() / ".image-gen-free")
).resolve()
PROFILES_ROOT = PLUGIN_HOME / "profiles"
DEFAULT_CONFIG_FILE = PLUGIN_HOME / "config.json"
DEFAULT_CHROME_PROFILE_DIR = PLUGIN_HOME / "chrome-profile"
LEGACY_ASSETSTUDIO_PROFILE_DIR = (Path.home() / ".assetstudio" / "chrome-profile").resolve()
CHROME_PROFILE_DIR = DEFAULT_CHROME_PROFILE_DIR
FALLBACK_CDP_PORTS = (9333, 9222, 9229)
FLOW_DOWNLOAD_DIR = PLUGIN_HOME / "downloads"
DEFAULT_OUTPUT_DIR = PLUGIN_HOME / "outputs"
DEFAULT_CHARACTERS_FILE = PLUGIN_HOME / "flow_characters.json"
DEFAULT_COOLDOWN_FILE = PLUGIN_HOME / "flow_cooldown.json"

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
VIDEO_EXTENSIONS = {".mp4", ".webm", ".mov"}
MEDIA_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS
_NATURAL_RE = re.compile(r"(\d+)")
_POLICY_ERROR_RE = re.compile(
    r"(polic|violat|prominent|safety|not allowed|guideline|chính sách|vi phạm)",
    re.I,
)
ASSET_PREFIX = "asset:"
LATEST_IMAGE_MODEL = "latest"
_LEGACY_IMAGE_MODEL_RE = re.compile(r"^\s*(nano banana(\s*2)?|latest)?\s*$", re.I)


def _natural_sort_key(path: Path) -> list[Any]:
    return [int(part) if part.isdigit() else part.lower() for part in _NATURAL_RE.split(path.name)]


def in_english_url(url: str = FLOW_URL) -> str:
    """Đảm bảo URL Google Flow mở với tham số ngôn ngữ tiếng Anh ổn định."""
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    query["hl"] = ["en"]
    new_query = urllib.parse.urlencode(query, doseq=True)
    return urllib.parse.urlunparse(parsed._replace(query=new_query))


def find_chrome_executable() -> str | None:
    """Tìm đường dẫn trình duyệt Google Chrome có sẵn trên máy."""
    env_override = (
        os.environ.get("IMAGE_GEN_FREE_CHROME")
        or os.environ.get("ASSETSTUDIO_CHROME")
        or os.environ.get("FLOW_MCP_CHROME")
    )
    local_app = os.environ.get("LOCALAPPDATA", "")
    candidates = [
        env_override,
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path(local_app) / "Google/Chrome/Application/chrome.exe") if local_app else None,
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
    ]
    for item in candidates:
        if item and Path(item).is_file():
            return str(Path(item))
    return None


def detect_extension_by_magic_bytes(file_path: str | Path) -> str:
    """Đọc 12 byte đầu của file để xác định đúng định dạng ảnh hoặc ZIP."""
    p = Path(file_path)
    with p.open("rb") as fh:
        head = fh.read(12)
    if len(head) >= 3 and head[0] == 0xFF and head[1] == 0xD8 and head[2] == 0xFF:
        return ".jpg"
    if len(head) >= 4 and head[0] == 0x89 and head[1:4] == b"PNG":
        return ".png"
    if len(head) >= 12 and head[0:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    if len(head) >= 8 and head[4:8] == b"ftyp":
        return ".mp4"
    if len(head) >= 4 and head[0:4] == b"GIF8":
        return ".gif"
    if len(head) >= 4 and head[0:4] == b"PK\x03\x04":
        return ".zip"
    suffix = p.suffix.lower()
    return suffix if suffix in MEDIA_EXTENSIONS else ".bin"


def load_characters(store_path: str | Path | None = None) -> dict[str, Any]:
    """Đọc danh sách hồ sơ khóa nhân vật / phong cách đã lưu."""
    path = Path(store_path) if store_path else DEFAULT_CHARACTERS_FILE
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def list_characters(store_path: str | Path | None = None) -> list[dict[str, Any]]:
    return list(load_characters(store_path).values())


def upsert_character(
    character_id: str,
    *,
    name: str,
    description: str,
    reference_images: list[str] | None = None,
    background_mode: str = "none",
    store_path: str | Path | None = None,
) -> dict[str, Any]:
    """Lưu hoặc cập nhật hồ sơ CHARACTER LOCK để đồng bộ khi tạo ảnh."""
    cid = re.sub(r"[^a-zA-Z0-9_-]+", "_", character_id.strip()).strip("_")
    if not cid:
        raise ValueError("character_id không hợp lệ.")

    path = Path(store_path) if store_path else DEFAULT_CHARACTERS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    data = load_characters(path)
    valid_bg = (
        background_mode
        if background_mode in ("none", "transparent", "green", "magenta", "white")
        else "none"
    )
    entry = {
        "id": cid,
        "name": name.strip() or cid,
        "description": description.strip(),
        "referenceImages": [
            str(Path(p).resolve()) for p in (reference_images or []) if str(p).strip()
        ],
        "backgroundMode": valid_bg,
        "updatedAt": int(time.time() * 1000),
    }
    data[cid] = entry
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return entry


def build_flow_prompt(
    prompt: str,
    *,
    character_id: str = "",
    background_mode: str = "none",
    no_text: bool = True,
    store_path: str | Path | None = None,
) -> tuple[str, list[str]]:
    """Ghép prompt cuối cùng (kèm Character Lock, nền tùy chọn) và thu thập ảnh tham chiếu của nhân vật."""
    parts: list[str] = []
    char_refs: list[str] = []
    bg = (background_mode or "none").strip().lower()

    if character_id.strip():
        chars = load_characters(store_path)
        char = chars.get(character_id.strip())
        if not char:
            raise ValueError(f"Chưa tìm thấy nhân vật '{character_id}' trong danh sách Character Lock.")
        if char.get("description"):
            parts.append(f"CHARACTER LOCK ({char['name']}): {char['description']}.")
        char_refs = [str(p) for p in char.get("referenceImages", []) if str(p).strip()]
        if bg == "none" and char.get("backgroundMode") in ("transparent", "green", "magenta", "white"):
            bg = char["backgroundMode"]

    cleaned_prompt = prompt.strip()
    if not cleaned_prompt:
        raise ValueError("Prompt không được để trống.")
    parts.append(cleaned_prompt)

    if bg == "transparent":
        parts.append(
            "Isolated full subject centered with generous margin around all edges, "
            "on a clean transparent PNG background, clean cutout edges, no background scenery, no checkerboard pattern."
        )
    elif bg == "green":
        parts.append(
            "Solid flat pure green chroma-key background (#00FF00), no gradient, no shadow, no ground line."
        )
    elif bg == "magenta":
        parts.append(
            "Solid flat pure magenta chroma-key background (#FF00FF), no gradient, no shadow, no ground line."
        )
    elif bg == "white":
        parts.append("Solid flat pure white background (#FFFFFF), clean centered subject.")

    if no_text:
        parts.append("NO TEXT, NO SUBTITLES, NO CAPTIONS, NO WATERMARK ON SCREEN.")

    final_prompt = " ".join(p for p in parts if p).strip()
    return final_prompt, char_refs


def unpack_flow_takes(zip_path: str | Path, output_dir: str | Path, stem: str) -> list[str]:
    """Giải nén file ZIP nhiều biến thể từ Google Flow và đặt tên kèm đúng phần mở rộng ảnh."""
    src_zip = Path(zip_path).resolve()
    dst_dir = Path(output_dir).resolve()
    dst_dir.mkdir(parents=True, exist_ok=True)
    safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", stem.strip()).strip("_") or "flow_image"

    extracted_files: list[str] = []
    with tempfile.TemporaryDirectory(prefix="flow-img-unpack-") as tmp_dir:
        with zipfile.ZipFile(src_zip, "r") as zf:
            zf.extractall(tmp_dir)
        inner_files = sorted(
            [p for p in Path(tmp_dir).rglob("*") if p.is_file()],
            key=_natural_sort_key,
        )
        for idx, inner in enumerate(inner_files, start=1):
            ext = detect_extension_by_magic_bytes(inner)
            if ext not in MEDIA_EXTENSIONS:
                continue
            dest = dst_dir / (f"{safe_stem}-v{idx}{ext}" if idx > 1 else f"{safe_stem}{ext}")
            shutil.copy2(inner, dest)
            extracted_files.append(str(dest))

    if not extracted_files:
        raise ValueError(f"File ZIP từ Google Flow không chứa ảnh hợp lệ: {src_zip}")
    return extracted_files


def get_cooldown_status(cooldown_path: str | Path | None = None) -> dict[str, Any]:
    """Kiểm tra trạng thái thời gian nghỉ chống giới hạn tốc độ của Google Flow."""
    path = Path(cooldown_path) if cooldown_path else DEFAULT_COOLDOWN_FILE
    if not path.is_file():
        return {"active": False, "remainingSeconds": 0}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        until_ts = float(data.get("untilTs", 0))
    except (json.JSONDecodeError, OSError, ValueError):
        return {"active": False, "remainingSeconds": 0}
    rem = max(0, int(round(until_ts - time.time())))
    return {"active": rem > 0, "remainingSeconds": rem, "reason": data.get("reason", "")}


def trigger_cooldown(
    seconds: int = 3600,
    reason: str = "rate_limit",
    cooldown_path: str | Path | None = None,
) -> None:
    path = Path(cooldown_path) if cooldown_path else DEFAULT_COOLDOWN_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"untilTs": time.time() + max(1, int(seconds)), "reason": reason}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _sanitize_profile_name(name: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip().lower()).strip("_")
    return cleaned or "default"


def _load_plugin_config() -> dict[str, Any]:
    if not DEFAULT_CONFIG_FILE.is_file():
        return {
            "activeProfile": "default",
            "profilePorts": {},
            "profileProjects": {},
            "hideChrome": False,
            "autoClose": False,
            "lowRam": False,
        }
    try:
        raw = json.loads(DEFAULT_CONFIG_FILE.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            raw.setdefault("activeProfile", "default")
            raw.setdefault("profilePorts", {})
            raw.setdefault("profileProjects", {})
            raw.setdefault("hideChrome", False)
            raw.setdefault("autoClose", False)
            raw.setdefault("lowRam", False)
            return raw
    except (json.JSONDecodeError, OSError):
        pass
    return {
        "activeProfile": "default",
        "profilePorts": {},
        "profileProjects": {},
        "hideChrome": False,
        "autoClose": False,
        "lowRam": False,
    }


def get_hide_chrome() -> bool:
    """Kiểm tra chế độ ẩn cửa sổ Chrome (ưu tiên biến môi trường IMAGE_GEN_FREE_HIDE_WINDOW)."""
    if os.environ.get("IMAGE_GEN_FREE_HIDE_WINDOW", "").strip() != "":
        return _env_truthy("IMAGE_GEN_FREE_HIDE_WINDOW")
    return bool(_load_plugin_config().get("hideChrome", False))


def set_hide_chrome(hidden: bool) -> bool:
    """Bật hoặc tắt chế độ ẩn cửa sổ Chrome khi tạo ảnh/video."""
    cfg = _load_plugin_config()
    cfg["hideChrome"] = bool(hidden)
    _save_plugin_config(cfg)
    return bool(hidden)


def get_auto_close() -> bool:
    """Kiểm tra chế độ tự đóng Chrome sau mỗi lần tạo ảnh/video."""
    if os.environ.get("IMAGE_GEN_FREE_AUTO_CLOSE", "").strip() != "":
        return _env_truthy("IMAGE_GEN_FREE_AUTO_CLOSE")
    return bool(_load_plugin_config().get("autoClose", False))


def set_auto_close(enabled: bool) -> bool:
    """Bật hoặc tắt chế độ tự đóng Chrome sau khi tạo xong."""
    cfg = _load_plugin_config()
    cfg["autoClose"] = bool(enabled)
    _save_plugin_config(cfg)
    return bool(enabled)


def get_low_ram() -> bool:
    """Kiểm tra chế độ tiết kiệm RAM cho Chrome (VPS 1–2 GiB)."""
    if os.environ.get("IMAGE_GEN_FREE_LOW_RAM", "").strip() != "":
        return _env_truthy("IMAGE_GEN_FREE_LOW_RAM")
    return bool(_load_plugin_config().get("lowRam", False))


def set_low_ram(enabled: bool) -> bool:
    """Bật hoặc tắt chế độ tiết kiệm RAM cho Chrome."""
    cfg = _load_plugin_config()
    cfg["lowRam"] = bool(enabled)
    _save_plugin_config(cfg)
    return bool(enabled)


def _save_plugin_config(cfg: dict[str, Any]) -> None:
    DEFAULT_CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def _read_profile_google_emails(profile_dir: Path) -> list[str]:
    """Đọc danh sách email Google đang đăng nhập trong profile Chrome (nếu có)."""
    prefs = profile_dir / "Default" / "Preferences"
    if not prefs.is_file():
        return []
    try:
        data = json.loads(prefs.read_text(encoding="utf-8"))
        accounts = data.get("account_info")
        if not isinstance(accounts, list):
            return []
        emails = [str(item.get("email") or "").strip() for item in accounts if isinstance(item, dict)]
        return [e for e in emails if e]
    except (json.JSONDecodeError, OSError):
        return []


def _profile_has_google_account(profile_dir: Path) -> bool:
    """Kiểm tra profile Chrome đã từng đăng nhập tài khoản Google hay chưa."""
    return len(_read_profile_google_emails(profile_dir)) > 0


def _profile_dir_for_name(profile_name: str) -> Path:
    pname = _sanitize_profile_name(profile_name)
    if pname == "default":
        return DEFAULT_CHROME_PROFILE_DIR
    if pname == "assetstudio":
        return LEGACY_ASSETSTUDIO_PROFILE_DIR
    return (PROFILES_ROOT / pname).resolve()


def _port_for_profile(profile_name: str, cfg: dict[str, Any]) -> int:
    pname = _sanitize_profile_name(profile_name)
    if pname in ("default", "assetstudio"):
        return CDP_PORT
    ports = cfg.setdefault("profilePorts", {})
    if pname in ports:
        return int(ports[pname])
    used = {CDP_PORT, *(int(v) for v in ports.values())}
    candidate = CDP_PORT + 1
    while candidate in used:
        candidate += 1
    ports[pname] = candidate
    _save_plugin_config(cfg)
    return candidate


def set_active_profile(profile_name: str) -> str:
    """Đặt profile mặc định đang hoạt động vào config.json."""
    pname = _sanitize_profile_name(profile_name)
    cfg = _load_plugin_config()
    cfg["activeProfile"] = pname
    _port_for_profile(pname, cfg)
    _save_plugin_config(cfg)
    return pname


def set_profile_project_url(profile_name: str, project_url: str) -> str:
    """Lưu hoặc xóa Google Flow Project URL gắn riêng cho từng profile."""
    pname = _sanitize_profile_name(profile_name)
    cfg = _load_plugin_config()
    projects = cfg.setdefault("profileProjects", {})
    cleaned = project_url.strip()
    if cleaned:
        projects[pname] = cleaned
    else:
        projects.pop(pname, None)
    _save_plugin_config(cfg)
    return cleaned


def get_profile_project_url(profile_name: str) -> str:
    """Đọc Google Flow Project URL đã lưu riêng cho profile (fallback sang FLOW_PROJECT_URL nếu có)."""
    pname = _sanitize_profile_name(profile_name)
    cfg = _load_plugin_config()
    saved = str(cfg.get("profileProjects", {}).get(pname) or "").strip()
    if saved:
        return saved
    env_url = os.environ.get("FLOW_PROJECT_URL", DEFAULT_PROJECT_URL).strip()
    if env_url and "${" not in env_url:
        return env_url
    return ""


def list_profiles() -> list[dict[str, Any]]:
    """Liệt kê toàn bộ Chrome profile khả dụng kèm email Google đã đăng nhập, Project URL và trạng thái active."""
    cfg = _load_plugin_config()
    active = _sanitize_profile_name(str(cfg.get("activeProfile") or "default"))
    names: list[str] = ["default"]
    if LEGACY_ASSETSTUDIO_PROFILE_DIR.is_dir():
        names.append("assetstudio")
    if PROFILES_ROOT.is_dir():
        for child in sorted(PROFILES_ROOT.iterdir(), key=lambda p: p.name.lower()):
            if child.is_dir():
                cname = _sanitize_profile_name(child.name)
                if cname not in names:
                    names.append(cname)
    if active not in names:
        names.append(active)

    results: list[dict[str, Any]] = []
    projects = cfg.get("profileProjects", {})
    for name in names:
        pdir = _profile_dir_for_name(name)
        emails = _read_profile_google_emails(pdir)
        results.append(
            {
                "name": name,
                "path": str(pdir),
                "exists": pdir.is_dir(),
                "emails": emails,
                "loggedIn": len(emails) > 0,
                "active": name == active,
                "cdpPort": _port_for_profile(name, cfg),
                "projectUrl": str(projects.get(name) or ""),
            }
        )
    return results


def resolve_profile(profile_name: str = "", *, activate: bool = False) -> tuple[str, Path, int]:
    """Xác định (tên profile, thư mục profile, cổng CDP); tự tạo thư mục mới nếu profile chưa tồn tại."""
    env_profile_dir = os.environ.get("IMAGE_GEN_FREE_PROFILE_DIR", "").strip()
    env_profile_name = os.environ.get("IMAGE_GEN_FREE_PROFILE", "").strip()
    if "${" in env_profile_name:
        env_profile_name = ""
    cfg = _load_plugin_config()

    if profile_name.strip():
        pname = _sanitize_profile_name(profile_name)
        if activate:
            cfg["activeProfile"] = pname
            _save_plugin_config(cfg)
        return pname, _profile_dir_for_name(pname), _port_for_profile(pname, cfg)

    if env_profile_dir:
        return "custom", Path(env_profile_dir).resolve(), CDP_PORT

    if env_profile_name:
        pname = _sanitize_profile_name(env_profile_name)
        return pname, _profile_dir_for_name(pname), _port_for_profile(pname, cfg)

    active = _sanitize_profile_name(str(cfg.get("activeProfile") or "default"))
    return active, _profile_dir_for_name(active), _port_for_profile(active, cfg)


def resolve_chrome_profile_dir(profile_name: str = "") -> Path:
    """Trả về đường dẫn thư mục profile Chrome hiện hành."""
    _, pdir, _ = resolve_profile(profile_name)
    return pdir


def _probe_cdp_port(cdp_port: int, timeout: float = 0.8, profile_name: str = "") -> dict[str, Any] | None:
    """Thăm dò nhanh 1 cổng Chrome CDP cục bộ."""
    pname, pdir, _ = resolve_profile(profile_name)
    url = f"http://127.0.0.1:{cdp_port}/json/version"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status == 200:
                info = json.loads(resp.read().decode("utf-8"))
                return {
                    "cdpUp": True,
                    "cdpPort": cdp_port,
                    "browser": info.get("Browser", "Chrome"),
                    "profile": pname,
                    "profileDir": str(pdir),
                    "emails": _read_profile_google_emails(pdir),
                }
    except (urllib.error.URLError, OSError, json.JSONDecodeError, ValueError):
        return None
    return None


def check_cdp_status(
    cdp_port: int = 0,
    timeout: float = 1.2,
    profile: str = "",
) -> dict[str, Any]:
    """Kiểm tra cổng Chrome CDP cho profile chỉ định (hoặc profile đang active)."""
    pname, pdir, default_port = resolve_profile(profile)
    target_port = int(cdp_port) if cdp_port else default_port
    hit = _probe_cdp_port(target_port, timeout=timeout, profile_name=pname)
    if hit is not None:
        return hit
    return {
        "cdpUp": False,
        "cdpPort": target_port,
        "chromeFound": find_chrome_executable() is not None,
        "profile": pname,
        "profileDir": str(pdir),
        "emails": _read_profile_google_emails(pdir),
    }


def _target_flow_url(profile_name: str = "") -> str:
    """Ưu tiên URL Project đã lưu riêng cho profile; nếu chưa có thì về trang chủ Flow."""
    pname, _, _ = resolve_profile(profile_name)
    raw = get_profile_project_url(pname)
    if raw and "flow.google.com" in raw and "${" not in raw:
        return in_english_url(raw)
    return in_english_url(FLOW_URL)


def _env_truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def _build_chrome_launch_args(
    chrome: str,
    profile_dir: Path,
    target_port: int,
    target_url: str,
    *,
    hidden: bool = False,
) -> list[str]:
    """Tạo danh sách cờ khởi chạy Google Chrome (hỗ trợ ẩn cửa sổ không cướp focus và tối ưu VPS)."""
    args = [
        chrome,
        f"--user-data-dir={profile_dir}",
        f"--remote-debugging-port={target_port}",
        "--window-size=1280,800",
        "--window-position=-2400,-2400" if hidden else "--window-position=100,80",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    is_linux = sys.platform.startswith("linux")
    if is_linux:
        args.append("--disable-dev-shm-usage")
        is_root = hasattr(os, "geteuid") and os.geteuid() == 0
        if is_root or _env_truthy("IMAGE_GEN_FREE_NO_SANDBOX"):
            args.append("--no-sandbox")
    elif _env_truthy("IMAGE_GEN_FREE_NO_SANDBOX"):
        args.append("--no-sandbox")

    if get_low_ram():
        args.extend(
            [
                "--disable-gpu",
                "--disable-software-rasterizer",
                "--disable-extensions",
                "--disable-background-networking",
                "--disable-sync",
                "--disable-default-apps",
                "--metrics-recording-only",
                "--no-pings",
                "--mute-audio",
                "--renderer-process-limit=2",
            ]
        )

    args.append(target_url)
    return args


def _set_chrome_window_visibility(cdp_port: int, *, hidden: bool) -> None:
    """Di chuyển cửa sổ Chrome đang chạy ra ngoài màn hình (ẩn) hoặc kéo về giữa màn hình (hiện)."""
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{cdp_port}")
            context = browser.contexts[0]
            page = next((p for p in context.pages if "flow.google.com" in p.url), None) or (
                context.pages[0] if context.pages else None
            )
            if page is None:
                return
            cdp = context.new_cdp_session(page)
            win = cdp.send("Browser.getWindowForTarget")
            win_id = win.get("windowId")
            if win_id is not None:
                bounds = (
                    {"left": -2400, "top": -2400, "width": 1280, "height": 800, "windowState": "normal"}
                    if hidden
                    else {"left": 100, "top": 80, "width": 1280, "height": 800, "windowState": "normal"}
                )
                cdp.send("Browser.setWindowBounds", {"windowId": win_id, "bounds": bounds})
            if not hidden:
                page.bring_to_front()
    except Exception:
        pass


def launch_flow_chrome(
    cdp_port: int = 0,
    profile: str = "",
    *,
    force_visible: bool = False,
) -> dict[str, Any]:
    """Khởi chạy Chrome cho đúng profile đã chọn (hỗ trợ chế độ ẩn cửa sổ không cướp focus)."""
    pname, profile_dir, default_port = resolve_profile(profile, activate=bool(profile.strip()))
    target_port = int(cdp_port) if cdp_port else default_port
    hidden = False if force_visible else get_hide_chrome()

    current = check_cdp_status(cdp_port=target_port, profile=pname)
    if current["cdpUp"]:
        if force_visible:
            _set_chrome_window_visibility(target_port, hidden=False)
        return current
    chrome = find_chrome_executable()
    if not chrome:
        raise RuntimeError(
            "Không tìm thấy Google Chrome trên máy. Đặt biến môi trường IMAGE_GEN_FREE_CHROME."
        )
    profile_dir.mkdir(parents=True, exist_ok=True)
    popen_kwargs: dict[str, Any] = {
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        popen_kwargs["creationflags"] = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "DETACHED_PROCESS", 0)
        )
        if hidden:
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = 4  # SW_SHOWNOACTIVATE: mở ngoài màn hình mà không cướp focus
            popen_kwargs["startupinfo"] = si
    else:
        popen_kwargs["start_new_session"] = True
    chrome_args = _build_chrome_launch_args(
        chrome, profile_dir, target_port, _target_flow_url(pname), hidden=hidden
    )
    subprocess.Popen(chrome_args, **popen_kwargs)
    for _ in range(30):
        time.sleep(0.5)
        status = check_cdp_status(cdp_port=target_port, profile=pname)
        if status["cdpUp"]:
            time.sleep(2.5)
            status["justLaunched"] = True
            status["hidden"] = hidden
            return status
    raise RuntimeError(f"Đã mở Chrome (profile '{pname}') nhưng cổng CDP {target_port} không phản hồi.")


def close_flow_chrome(cdp_port: int = 0, profile: str = "") -> dict[str, Any]:
    """Đóng sạch Chrome CDP qua Browser.close để lưu nguyên cookie và giải phóng RAM trên VPS."""
    status = check_cdp_status(cdp_port=cdp_port, profile=profile)
    if not status.get("cdpUp"):
        return {"ok": True, "closed": False, "message": "Chrome CDP hiện không chạy.", **status}

    active_port = int(status.get("cdpPort") or CDP_PORT)
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{active_port}")
            cdp = browser.new_browser_cdp_session()
            cdp.send("Browser.close")
    except Exception as exc:
        return {"ok": False, "closed": False, "error": f"Không thể gửi Browser.close tới Chrome: {exc}"}

    for _ in range(20):
        time.sleep(0.3)
        if not check_cdp_status(cdp_port=active_port, profile=profile).get("cdpUp"):
            return {
                "ok": True,
                "closed": True,
                "profile": status.get("profile"),
                "cdpPort": active_port,
                "message": "Đã đóng sạch Chrome và giải phóng RAM.",
            }
    return {"ok": True, "closed": False, "message": "Đã gửi lệnh đóng Chrome nhưng cổng CDP vẫn đang tắt dần."}


def _fetch_cdp_targets(cdp_port: int = CDP_PORT, timeout: float = 1.5) -> list[dict[str, Any]]:
    """Đọc danh sách tab đang mở từ Chrome CDP qua HTTP nhẹ (không cần mở Playwright)."""
    url = f"http://127.0.0.1:{cdp_port}/json/list"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            if resp.status == 200:
                raw = json.loads(resp.read().decode("utf-8"))
                return raw if isinstance(raw, list) else []
    except (urllib.error.URLError, OSError, json.JSONDecodeError, ValueError):
        return []
    return []


def inspect_flow_auth_status(cdp_port: int = 0, profile: str = "") -> dict[str, Any]:
    """Kiểm tra trạng thái CDP, đăng nhập Google Flow và tình trạng mở Project của profile đang chọn."""
    base = check_cdp_status(cdp_port=cdp_port, profile=profile)
    if not base.get("cdpUp"):
        return {
            **base,
            "loggedIn": bool(base.get("emails")),
            "projectOpen": False,
            "ready": False,
            "currentUrl": "",
            "needsAction": "LAUNCH_CHROME",
        }

    active_port = int(base.get("cdpPort") or CDP_PORT)
    targets = _fetch_cdp_targets(cdp_port=active_port)
    page_urls = [
        str(t.get("url") or "")
        for t in targets
        if t.get("type") == "page" and str(t.get("url") or "").startswith("http")
    ]
    flow_url = next((u for u in page_urls if "flow.google.com" in u), "")
    auth_url = next((u for u in page_urls if "accounts.google.com" in u), "")
    current_url = flow_url or auth_url

    if auth_url and not flow_url:
        return {
            **base,
            "loggedIn": False,
            "projectOpen": False,
            "ready": False,
            "currentUrl": auth_url,
            "needsAction": "SIGN_IN",
        }

    if flow_url and "/404" in flow_url:
        return {
            **base,
            "loggedIn": True,
            "projectOpen": False,
            "ready": False,
            "currentUrl": flow_url,
            "needsAction": "WRONG_ACCOUNT_OR_PROJECT_404",
        }

    if flow_url and "/project/" in flow_url:
        return {
            **base,
            "loggedIn": True,
            "projectOpen": True,
            "ready": True,
            "currentUrl": flow_url,
            "needsAction": "NONE",
        }
    if flow_url and "/about" not in flow_url and "accounts.google.com" not in flow_url:
        return {
            **base,
            "loggedIn": True,
            "projectOpen": False,
            "ready": False,
            "currentUrl": flow_url,
            "needsAction": "OPEN_PROJECT",
        }
    return {
        **base,
        "loggedIn": False,
        "projectOpen": False,
        "ready": False,
        "currentUrl": current_url,
        "needsAction": "SIGN_IN",
    }


def login_flow(
    cdp_port: int = 0,
    *,
    profile: str = "",
    wait_for_login: bool = False,
    timeout_seconds: int = 180,
) -> dict[str, Any]:
    """Mở Chrome Google Flow cho đúng profile (luôn hiện cửa sổ rõ để người dùng đăng nhập)."""
    launch_info = launch_flow_chrome(cdp_port=cdp_port, profile=profile, force_visible=True)
    active_port = int(launch_info.get("cdpPort") or CDP_PORT)
    pname = str(launch_info.get("profile") or "default")
    status = inspect_flow_auth_status(cdp_port=active_port, profile=pname)

    if not status.get("currentUrl") or "flow.google.com" not in str(status.get("currentUrl")):
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as pw:
                browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{active_port}")
                context = browser.contexts[0]
                page = next((p for p in context.pages if "flow.google.com" in p.url), None)
                if page is None:
                    page = context.new_page()
                    page.goto(_target_flow_url(), wait_until="domcontentloaded")
                page.bring_to_front()
        except Exception as exc:
            status["warning"] = f"Không thể tự chuyển tab bằng Playwright: {exc}"
        status = inspect_flow_auth_status(cdp_port=active_port, profile=pname)

    if wait_for_login and not status.get("ready"):
        deadline = time.time() + max(10, int(timeout_seconds))
        while time.time() < deadline:
            time.sleep(2.0)
            status = inspect_flow_auth_status(cdp_port=active_port, profile=pname)
            if status.get("ready"):
                break

    needs = status.get("needsAction")
    emails_str = ", ".join(status.get("emails") or []) or "chưa đăng nhập"
    if needs == "NONE":
        msg = f"Profile '{pname}' ({emails_str}) đã đăng nhập Google Flow và mở sẵn Project."
    elif needs == "WRONG_ACCOUNT_OR_PROJECT_404":
        msg = (
            f"WRONG_ACCOUNT_OR_PROJECT_404: Project URL cấu hình bị 404 trên profile '{pname}' ({emails_str}). "
            "Hãy đổi sang profile đúng tài khoản hoặc tạo profile mới bằng flow_image_login(profile='ten_moi')."
        )
    elif needs == "OPEN_PROJECT":
        msg = (
            f"Profile '{pname}' ({emails_str}) đã đăng nhập Google Flow. "
            "Hãy mở hoặc tạo 1 Project trên cửa sổ Chrome để bắt đầu sinh ảnh."
        )
    else:
        msg = (
            f"Đã mở Google Flow cho profile '{pname}' ({status.get('profileDir')}). "
            "Hãy đăng nhập tài khoản Google và mở 1 Project (chỉ cần làm 1 lần, cookie sẽ được lưu lại)."
        )

    return {
        **status,
        "ok": True,
        "message": msg,
    }


def export_flow_session(
    output_path: str = "",
    *,
    profile: str = "",
    cdp_port: int = 0,
) -> dict[str, Any]:
    """Xuất cookie phiên Google Flow (storage_state chuẩn Playwright) ra file JSON để nạp sang VPS/máy khác."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Chưa cài playwright Python. Chạy: pip install playwright") from exc

    launch_info = launch_flow_chrome(cdp_port=cdp_port, profile=profile)
    active_port = int(launch_info.get("cdpPort") or CDP_PORT)
    pname = str(launch_info.get("profile") or "default")

    dest = (
        Path(output_path).resolve()
        if output_path.strip()
        else (PLUGIN_HOME / f"session_{pname}.json").resolve()
    )
    dest.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{active_port}")
        context = browser.contexts[0]
        raw_state = context.storage_state()

    google_cookies = [
        c
        for c in (raw_state.get("cookies") or [])
        if "google.com" in str(c.get("domain") or "").lower()
    ]
    if not google_cookies:
        raise RuntimeError(
            f"Profile '{pname}' chưa có cookie Google nào để xuất. Hãy đăng nhập Google Flow trước."
        )

    payload = {
        "schema": "image-gen-free.session/v1",
        "exportedAt": int(time.time() * 1000),
        "profile": pname,
        "projectUrl": get_profile_project_url(pname),
        "cookies": google_cookies,
    }
    dest.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if os.name != "nt":
        try:
            os.chmod(dest, 0o600)
        except OSError:
            pass

    return {
        "ok": True,
        "profile": pname,
        "sessionPath": str(dest),
        "cookieCount": len(google_cookies),
        "hasProjectUrl": bool(payload["projectUrl"]),
        "note": "Bảo mật file session.json cẩn thận và xóa file tạm sau khi nạp xong trên VPS.",
    }


def import_flow_session(
    session_path: str,
    *,
    profile: str = "",
    cdp_port: int = 0,
) -> dict[str, Any]:
    """Nạp file session.json (cookie Playwright) vào profile Chrome trên VPS/máy mới bằng dòng lệnh không cần VNC."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Chưa cài playwright Python. Chạy: pip install playwright") from exc

    src = Path(session_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Không tìm thấy file session: {src}")

    data = json.loads(src.read_text(encoding="utf-8"))
    raw_cookies = data.get("cookies") if isinstance(data, dict) else None
    if not isinstance(raw_cookies, list) or not raw_cookies:
        raise ValueError("File session không hợp lệ hoặc không chứa danh sách cookies.")

    pname, _, _ = resolve_profile(profile, activate=bool(profile.strip()))
    saved_url = str(data.get("projectUrl") or "").strip()
    if saved_url and not get_profile_project_url(pname):
        set_profile_project_url(pname, saved_url)

    launch_info = launch_flow_chrome(cdp_port=cdp_port, profile=pname)
    active_port = int(launch_info.get("cdpPort") or CDP_PORT)

    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{active_port}")
        context = browser.contexts[0]
        context.add_cookies(raw_cookies)
        page = next((p for p in context.pages if "flow.google.com" in p.url), None)
        if page is None:
            page = context.new_page()
        page.goto(_target_flow_url(pname), wait_until="domcontentloaded")
        page.wait_for_timeout(3500)

    status = inspect_flow_auth_status(cdp_port=active_port, profile=pname)
    return {
        **status,
        "ok": True,
        "importedCookies": len(raw_cookies),
        "message": (
            "Nạp phiên thành công và đã sẵn sàng tạo ảnh/video."
            if status.get("ready")
            else (
                "Đã nạp cookie nhưng Google yêu cầu xác minh lại trên IP mới, hoặc chưa mở Project."
                if not status.get("loggedIn")
                else "Đã nạp cookie và đăng nhập thành công; hãy mở hoặc lưu Project URL."
            )
        ),
    }


def flow_selector_pattern(kind: str, value: str = "") -> re.Pattern[str]:
    """Tạo regex khớp nhãn ARIA/text song ngữ Anh - Việt cho giao diện Google Flow."""
    if kind == "mode_image":
        return re.compile(r"^\s*(Image|Hình ảnh)\s*$", re.I)
    if kind == "mode_video":
        return re.compile(r"^\s*Video\s*$", re.I)
    if kind == "video_frames":
        return re.compile(r"\b(Frames|Khung hình)\b", re.I)
    if kind == "video_ingredients":
        return re.compile(r"\b(Ingredients|Thành phần|Nguyên liệu)\b", re.I)
    if kind == "aspect":
        return re.compile(rf"(?:^|\s){re.escape(value.strip())}(?:\s|$)")
    if kind == "duration":
        return re.compile(rf"(?:^|\s){re.escape(value.strip())}s(?:\s|$)", re.I)
    if kind == "resolution":
        return re.compile(rf"(?:^|\s){re.escape(value.strip())}", re.I)
    if kind == "variants":
        return re.compile(rf"(?:^|\s)x{re.escape(value.strip())}(?:\s|$)", re.I)
    if kind == "more_options":
        return re.compile(r"(More options|Tu[ỳy] chọn khác|Lựa chọn khác)", re.I)
    if kind == "download":
        return re.compile(r"\b(Download|Tải xuống)\b", re.I)
    if kind == "original":
        return re.compile(r"(original|\b1K\b|\b720p\b|k[ií]ch th[uư][oơớ]c g[oôố]c|chất lượng gốc)", re.I)
    if kind == "upscale_2k":
        return re.compile(r"(\b2K\b|\b1080p\b)", re.I)
    if kind == "account_details":
        return re.compile(r"(Account details|Chi tiết tài khoản)", re.I)
    if kind == "close_account":
        return re.compile(r"(Close account panel|Đóng bảng tài khoản)", re.I)
    if kind == "credits_link":
        return re.compile(r"(Google Flow credits|tín dụng Google Flow)", re.I)
    if kind == "credit_quote":
        return re.compile(r"^\s*\d[\d,]*\s*(credits?|tín dụng)\s*$", re.I)
    if kind == "add_media":
        return re.compile(r"(Add media menu|Trình đơn thêm nội dung nghe nhìn)", re.I)
    if kind == "upload_item":
        return re.compile(r"^\s*(Upload|Tải lên)\s*$", re.I)
    if kind == "select_model":
        return re.compile(r"(Select model family|Chọn dòng mô hình|Chọn mô hình)", re.I)
    if kind == "retry":
        return re.compile(r"^\s*(Retry|Thử lại)\s*$", re.I)
    raise ValueError(f"Không hỗ trợ loại selector Flow: {kind}")


def newest_nano_banana(names: list[str]) -> int:
    """Chọn chỉ số model Nano Banana có số phiên bản cao nhất (bỏ qua các bản Lite)."""

    def _ver(text: str) -> list[int] | None:
        m = re.search(r"nano banana\s+(\d+(?:\.\d+)*)", text, re.I)
        if not m:
            return None
        return [int(x) for x in m.group(1).split(".")]

    best_idx = -1
    best_ver: list[int] = []
    for idx, name in enumerate(names):
        if re.search(r"\blite\b", name, re.I):
            continue
        ver = _ver(name)
        if not ver:
            continue
        max_len = max(len(ver), len(best_ver))
        padded_cur = ver + [0] * (max_len - len(ver))
        padded_best = best_ver + [0] * (max_len - len(best_ver))
        if best_idx < 0 or padded_cur > padded_best:
            best_idx = idx
            best_ver = ver
    return best_idx


def _clear_backdrops(page: Any) -> None:
    """Đóng các lớp phủ cdk-overlay-backdrop đang cản click trên Google Flow."""
    showing = page.locator(".cdk-overlay-backdrop.cdk-overlay-backdrop-showing")
    for _ in range(4):
        if showing.count() == 0:
            break
        try:
            showing.last.click(force=True, timeout=2000)
        except Exception:
            page.keyboard.press("Escape")
        page.wait_for_timeout(300)


def _dismiss_overlays(page: Any) -> None:
    """Đóng popover/menu và bảng tài khoản nếu đang mở."""
    page.keyboard.press("Escape")
    close_panel = page.get_by_role("button", name=flow_selector_pattern("close_account")).first
    if close_panel.count() > 0 and close_panel.is_visible():
        try:
            close_panel.click(timeout=3000)
        except Exception:
            pass
    _clear_backdrops(page)


def _scroll_grid_to_top(page: Any) -> None:
    page.evaluate("() => document.querySelectorAll('.page-container').forEach(e => e.scrollTop = 0)")
    page.wait_for_timeout(300)


def _ensure_direct_composer(page: Any) -> Any:
    """Đưa Google Flow về chế độ nhập trực tiếp (tắt sidebar Agent và công tắc Flow Agent nếu đang bật)."""
    settings_btn = page.locator(
        'button.settings-trigger-button, button[aria-label="Settings trigger"], button[aria-label="Điều kiện kích hoạt cài đặt"]'
    ).first
    if not settings_btn.is_visible():
        close_agent = page.locator(
            'button[aria-label="Đóng"]:has-text("right_panel_close"), '
            'button[aria-label="Close"]:has-text("right_panel_close"), '
            'button.header-action[aria-label="Đóng"], '
            'button.header-action[aria-label="Close"]'
        ).first
        if close_agent.count() > 0 and close_agent.is_visible():
            close_agent.click()
            page.wait_for_timeout(600)
        agent_chip = page.locator(
            'button.switch.checked, '
            'button[aria-label*="Flow Agent"][aria-pressed="true"], '
            'button[aria-label*="Tác nhân"][aria-pressed="true"], '
            'button.agent-mode-chip.agent-mode-chip-checked'
        ).first
        if agent_chip.count() > 0 and agent_chip.is_visible():
            agent_chip.click()
            page.wait_for_timeout(600)
    return settings_btn


def _open_settings_popover(page: Any, settings_btn: Any) -> None:
    mode_probe = page.get_by_role("radio", name=flow_selector_pattern("mode_image")).first
    for _ in range(3):
        if mode_probe.is_visible():
            return
        settings_btn.click()
        page.wait_for_timeout(500)
    if not mode_probe.is_visible():
        raise RuntimeError("Không thể mở bảng cài đặt tạo ảnh/video trên Google Flow.")


def _close_settings_popover(page: Any, settings_btn: Any) -> None:
    popover = page.locator(".cdk-overlay-pane:has(.credit-cost-label)")
    for _ in range(3):
        if popover.count() == 0:
            return
        page.evaluate("() => document.activeElement?.blur?.()")
        page.keyboard.press("Escape")
        page.wait_for_timeout(350)
    if popover.count() > 0:
        try:
            settings_btn.click(timeout=3000)
        except Exception:
            _clear_backdrops(page)


def _pick_flow_radio(page: Any, settings_btn: Any, pattern: re.Pattern[str], label: str) -> None:
    radio = page.get_by_role("radio", name=pattern).first
    if not radio.is_visible():
        _open_settings_popover(page, settings_btn)
    if not radio.is_visible():
        raise RuntimeError(f"Google Flow không có tùy chọn '{label}' cho chế độ/model hiện tại.")
    aria_checked = (radio.get_attribute("aria-checked") or "").strip().lower()
    if aria_checked != "true":
        radio.click()
        page.wait_for_timeout(450)


def _pick_flow_model(page: Any, model: str) -> None:
    """Chọn model cụ thể hoặc tự chọn Nano Banana mới nhất trên menu model của Flow."""
    btn = page.get_by_role("button", name=flow_selector_pattern("select_model")).first
    if btn.count() == 0 or not btn.is_visible():
        return
    latest = model == LATEST_IMAGE_MODEL
    shown = re.sub(r"\s+", " ", btn.inner_text() or "").strip()
    if not latest and model.lower() in shown.lower():
        return
    btn.click()
    items = page.get_by_role("menuitem")
    items.first.wait_for(state="visible", timeout=5000)
    names = [re.sub(r"\s+", " ", t).strip() for t in items.all_inner_texts()]
    idx = (
        newest_nano_banana(names)
        if latest
        else next((i for i, n in enumerate(names) if model.lower() in n.lower()), -1)
    )
    if idx < 0 or (latest and names[idx] in shown):
        page.keyboard.press("Escape")
        _clear_backdrops(page)
        if idx < 0 and not latest:
            raise RuntimeError(f"Không tìm thấy model '{model}'. Các model hiện có: {', '.join(names)}")
        return
    items.nth(idx).click()
    page.wait_for_timeout(600)


def _read_live_credit_quote(page: Any) -> int | None:
    """Đọc số credits dự kiến hiển thị trực tiếp trên popover cài đặt của Google Flow."""
    quote_link = page.get_by_role("link", name=flow_selector_pattern("credit_quote")).first
    if quote_link.count() > 0 and quote_link.is_visible():
        txt = quote_link.inner_text() or ""
        m = re.search(r"(\d[\d,]*)", txt)
        if m:
            return int(m.group(1).replace(",", ""))
    label = page.locator(".credit-cost-label").first
    if label.count() > 0 and label.is_visible():
        txt = label.inner_text() or ""
        m = re.search(r"(\d[\d,]*)", txt)
        if m:
            return int(m.group(1).replace(",", ""))
    return None


def _pick_flow_aspect_ratio(page: Any, settings_btn: Any, aspect: str) -> None:
    """Chọn tỉ lệ khung hình (hỗ trợ cả Dropdown mới ở chế độ Image lẫn Radio ở chế độ Video)."""
    cleaned = aspect.strip()
    if not cleaned:
        return

    # 1. Chế độ Image mới dùng nút Dropdown (aria-label="Aspect ratio: 16:9" hoặc tiếng Việt).
    ar_btn = page.locator(
        '.cdk-overlay-pane button[aria-label^="Aspect ratio"], '
        '.cdk-overlay-pane button[aria-label^="Tỷ lệ"], '
        '.cdk-overlay-pane button[aria-label^="Tỉ lệ"]'
    ).first
    if ar_btn.count() > 0 and ar_btn.is_visible():
        cur_text = (ar_btn.get_attribute("aria-label") or "") + " " + (ar_btn.inner_text() or "")
        if re.search(rf"(?:^|[:\s]){re.escape(cleaned)}(?:\s|$)", cur_text):
            return
        ar_btn.click()
        items = page.locator('[role="menuitemradio"], [role="menuitem"], [role="option"]')
        items.first.wait_for(state="visible", timeout=4000)
        target_item = items.filter(has_text=re.compile(rf"(?:^|\s){re.escape(cleaned)}(?:\s|$)")).first
        if target_item.count() > 0 and target_item.is_visible():
            target_item.click()
            page.wait_for_timeout(450)
        else:
            page.keyboard.press("Escape")
            _clear_backdrops(page)
        return

    # 2. Chế độ Video dùng các nút Radio (16:9 / 9:16).
    ar_radio = page.get_by_role("radio", name=flow_selector_pattern("aspect", cleaned)).first
    if ar_radio.count() > 0 and ar_radio.is_visible():
        _pick_flow_radio(page, settings_btn, flow_selector_pattern("aspect", cleaned), cleaned)


def _apply_flow_settings(page: Any, settings_btn: Any, params: dict[str, Any]) -> int | None:
    """Áp dụng chế độ Image/Video, tỉ lệ, model, độ phân giải, thời lượng, biến thể và đọc báo giá credits."""
    media_type = "video" if str(params.get("type") or "image").lower() == "video" else "image"
    frames_mode = bool(params.get("first_frame") or params.get("last_frame"))
    variants = max(1, min(4, int(params.get("variants") or 1)))

    _open_settings_popover(page, settings_btn)
    _pick_flow_radio(
        page,
        settings_btn,
        flow_selector_pattern("mode_video" if media_type == "video" else "mode_image"),
        media_type,
    )

    if media_type == "video":
        sub_kind = "video_frames" if frames_mode else "video_ingredients"
        sub_radio = page.get_by_role("radio", name=flow_selector_pattern(sub_kind)).first
        if sub_radio.count() > 0 and sub_radio.is_visible():
            _pick_flow_radio(page, settings_btn, flow_selector_pattern(sub_kind), sub_kind)

    aspect = str(params.get("aspect_ratio") or "").strip()
    if aspect:
        _pick_flow_aspect_ratio(page, settings_btn, aspect)

    raw_model = str(params.get("model") or "").strip()
    if media_type == "image" and _LEGACY_IMAGE_MODEL_RE.match(raw_model):
        _pick_flow_model(page, LATEST_IMAGE_MODEL)
    elif raw_model and raw_model.lower() != "latest":
        _pick_flow_model(page, raw_model)

    if media_type == "video":
        res = str(params.get("resolution") or "").strip()
        if res:
            res_radio = page.get_by_role("radio", name=flow_selector_pattern("resolution", res)).first
            if res_radio.count() > 0 and res_radio.is_visible():
                _pick_flow_radio(page, settings_btn, flow_selector_pattern("resolution", res), res)
        dur = int(params.get("duration") or 0)
        if dur > 0:
            dur_radio = page.get_by_role("radio", name=flow_selector_pattern("duration", str(dur))).first
            if dur_radio.count() > 0 and dur_radio.is_visible():
                _pick_flow_radio(page, settings_btn, flow_selector_pattern("duration", str(dur)), f"{dur}s")

    var_radio = page.get_by_role("radio", name=flow_selector_pattern("variants", str(variants))).first
    if var_radio.count() > 0 and var_radio.is_visible():
        _pick_flow_radio(page, settings_btn, flow_selector_pattern("variants", str(variants)), f"x{variants}")

    page.wait_for_timeout(500)
    quoted = _read_live_credit_quote(page)
    _close_settings_popover(page, settings_btn)
    return quoted


def read_account_credits(profile: str = "", cdp_port: int = 0) -> dict[str, Any]:
    """Đọc số dư credits thực tế và gói tài khoản trực tiếp từ UI Google Flow."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Chưa cài playwright Python. Chạy: pip install playwright") from exc

    status = inspect_flow_auth_status(cdp_port=cdp_port, profile=profile)
    if not status.get("cdpUp") or not status.get("projectOpen"):
        return {
            "ok": False,
            "creditsRemaining": None,
            "plan": None,
            "error": "Cần mở Chrome Google Flow vào 1 Project trước khi đọc số dư credits.",
            "status": status,
        }

    active_port = int(status.get("cdpPort") or CDP_PORT)
    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{active_port}")
        context = browser.contexts[0]
        page = next((p for p in context.pages if "flow.google.com" in p.url), None)
        if page is None:
            return {"ok": False, "creditsRemaining": None, "plan": None, "error": "Không tìm thấy tab Flow."}

        _dismiss_overlays(page)
        _scroll_grid_to_top(page)
        acc_btn = page.get_by_role("button", name=flow_selector_pattern("account_details")).first
        plan_text: str | None = None
        credits: int | None = None
        if acc_btn.count() > 0 and acc_btn.is_visible():
            raw_plan = (acc_btn.inner_text() or "").strip()
            plan_text = raw_plan.splitlines()[0].strip() if raw_plan else None
            acc_btn.click(timeout=5000)
            try:
                link = page.get_by_role("link", name=flow_selector_pattern("credits_link")).first
                link.wait_for(state="visible", timeout=5000)
                digits = re.sub(r"[^\d]", "", link.inner_text() or "")
                credits = int(digits) if digits else None
            except Exception:
                credits = None
            finally:
                _dismiss_overlays(page)
                page.wait_for_timeout(300)

        return {
            "ok": True,
            "profile": status.get("profile"),
            "emails": status.get("emails"),
            "plan": plan_text,
            "creditsRemaining": credits,
        }


def _upload_asset_to_project(page: Any, file_path: str, tag: str) -> str:
    """Upload file cục bộ với tên duy nhất vào thư viện Project của Flow (hoặc trả về tên nếu dùng asset:)."""
    if file_path.startswith(ASSET_PREFIX):
        return file_path[len(ASSET_PREFIX) :].strip()
    src = Path(file_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Không tìm thấy ảnh nguồn: {src}")

    unique_name = f"igf-{uuid.uuid4().hex[:6]}-{tag}{src.suffix.lower()}"
    tmp_dir = Path(tempfile.mkdtemp(prefix="igf-upload-"))
    staged = tmp_dir / unique_name
    shutil.copy2(src, staged)

    _scroll_grid_to_top(page)
    add_btn = page.get_by_role("button", name=flow_selector_pattern("add_media")).first
    if add_btn.count() == 0 or not add_btn.is_visible():
        raise RuntimeError("NO_ADD_MEDIA_BTN")
    add_btn.click()
    with page.expect_file_chooser(timeout=10000) as fc_info:
        page.get_by_role("menuitem", name=flow_selector_pattern("upload_item")).first.click()
    fc_info.value.set_files(str(staged))

    tile = page.locator(f'flow-grid-tile-container[aria-label="{unique_name}"]:has([data-media-id])').first
    tile.wait_for(state="attached", timeout=90000)
    page.wait_for_timeout(900)
    return unique_name


def _attach_asset_via_picker(page: Any, opener: Any, asset_name: str, *, confirm_add: bool = False) -> None:
    """Mở Asset Picker và chọn chính xác tài sản theo tên đã upload."""
    asset_list = page.get_by_role("listbox", name=re.compile(r"(Asset list|Danh sách nội dung)", re.I)).first
    all_tab = page.get_by_role("tab", name=re.compile(r"^\s*(All|Tất cả)\s*$", re.I)).first

    opened = False
    for attempt in range(3):
        if attempt > 0:
            page.keyboard.press("Escape")
            page.wait_for_timeout(600)
        opener.click()
        page.wait_for_timeout(700)
        if asset_list.is_visible() or all_tab.is_visible():
            opened = True
            break
    if not opened:
        raise RuntimeError(f"Không thể mở bộ chọn tài sản Flow để gắn '{asset_name}'.")

    if all_tab.is_visible() and (all_tab.get_attribute("aria-selected") or "") != "true":
        all_tab.click()
        page.wait_for_timeout(800)

    opt = asset_list.get_by_role("option", name=re.compile(rf"^{re.escape(asset_name)}", re.I)).first
    if opt.count() == 0 or not opt.is_visible():
        raise RuntimeError(f"Không tìm thấy tài sản '{asset_name}' trong thư viện Project Flow.")
    opt.click()
    page.wait_for_timeout(500)

    if confirm_add:
        add_btn = page.get_by_role("button", name=re.compile(r"(Add to prompt|Thêm vào câu lệnh)", re.I)).first
        if add_btn.count() > 0 and add_btn.is_visible():
            add_btn.click()
            page.wait_for_timeout(500)


def _clear_attached_references(page: Any) -> None:
    """Gỡ các ảnh tham chiếu còn dính từ lượt tạo trước trong khung prompt (nếu có)."""
    remove_btns = page.locator(
        'button[aria-label*="Remove"], button[aria-label*="Xóa"], button[aria-label*="Gỡ"]'
    )
    count = min(remove_btns.count(), 8)
    for _ in range(count):
        btn = remove_btns.first
        if not btn.is_visible():
            break
        btn.click()
        page.wait_for_timeout(200)


def _upload_reference_images(page: Any, reference_images: list[str]) -> None:
    """Đính kèm ảnh tham chiếu bằng Asset Picker chính xác (hỗ trợ asset:<tên>, fallback input[type=file])."""
    if not reference_images:
        return

    _clear_attached_references(page)
    composer_add = page.locator(
        'button[aria-label="Add ingredients to prompt"], '
        'button[aria-label="Thêm thành phần vào ô nhập câu lệnh"]'
    ).first

    if composer_add.count() > 0 and composer_add.is_visible():
        try:
            for idx, item in enumerate(reference_images[:3], start=1):
                asset_name = _upload_asset_to_project(page, item, f"ref{idx}")
                _attach_asset_via_picker(page, composer_add, asset_name, confirm_add=True)
            return
        except RuntimeError as exc:
            if "NO_ADD_MEDIA_BTN" not in str(exc):
                raise

    # Fallback trực tiếp cho trường hợp file cục bộ khi không dùng picker.
    valid_paths: list[str] = []
    for raw_path in reference_images:
        if raw_path.startswith(ASSET_PREFIX):
            raise RuntimeError("Không tìm thấy nút Asset Picker để gắn tài sản 'asset:...' có sẵn.")
        p = Path(raw_path).resolve()
        if not p.is_file():
            raise FileNotFoundError(f"Không tìm thấy ảnh tham chiếu: {p}")
        valid_paths.append(str(p))

    file_input = page.locator('input[type="file"]').first
    if file_input.count() == 0:
        raise RuntimeError(
            "Không tìm thấy ô input[type='file'] để đính kèm ảnh tham chiếu trên Google Flow."
        )
    file_input.set_input_files(valid_paths)
    page.wait_for_timeout(1200)


def _attach_video_frames(page: Any, first_frame: str = "", last_frame: str = "") -> None:
    """Gắn ảnh đầu (Start/First frame) và ảnh cuối (End/Last frame) cho chế độ Video Frames."""
    if not first_frame and not last_frame:
        return
    _clear_attached_references(page)
    if first_frame:
        first_name = _upload_asset_to_project(page, first_frame, "start")
        start_btn = page.get_by_role("button", name=re.compile(r"(Start|First frame|Khung hình đầu|Bắt đầu)", re.I)).first
        _attach_asset_via_picker(page, start_btn, first_name, confirm_add=False)
    if last_frame:
        last_name = _upload_asset_to_project(page, last_frame, "end")
        end_btn = page.get_by_role("button", name=re.compile(r"(End|Last frame|Khung hình cuối|Kết thúc)", re.I)).first
        _attach_asset_via_picker(page, end_btn, last_name, confirm_add=False)


def _inspect_new_error_tile(page: Any, before_ids: set[str]) -> tuple[bool, str]:
    """Kiểm tra xem có flow-error-tile mới xuất hiện phía trên các tile cũ hay không."""
    info = page.evaluate(
        """(seenIds) => {
            const seen = new Set(seenIds);
            for (const tile of document.querySelectorAll('flow-grid-tile-container')) {
                const m = tile.querySelector('img[data-media-id], video[data-media-id]');
                const id = m?.getAttribute('data-media-id') || ('title:' + (tile.getAttribute('aria-label') || ''));
                if (id && seen.has(id)) break;
                const errEl = tile.querySelector('flow-error-tile');
                if (errEl) {
                    const msg = (errEl.querySelector('.error-message-text')?.innerText || errEl.innerText || '').replace(/\\s+/g, ' ').trim();
                    return { found: true, message: msg };
                }
            }
            return { found: false, message: '' };
        }""",
        list(before_ids),
    )
    return bool(info.get("found")), str(info.get("message") or "")


def _retry_first_error_tile(page: Any) -> bool:
    """Bấm nút Retry miễn phí của Google Flow trên tile lỗi tạm thời (nếu có)."""
    err_tile = page.locator("flow-grid-tile-container:has(flow-error-tile)").first
    if err_tile.count() == 0:
        return False
    err_tile.scroll_into_view_if_needed()
    err_tile.hover()
    page.wait_for_timeout(400)
    retry_btn = err_tile.get_by_role("button", name=flow_selector_pattern("retry")).first
    if retry_btn.count() > 0 and retry_btn.is_visible():
        retry_btn.click()
        page.wait_for_timeout(800)
        return True
    return False


def _ensure_project_open(page: Any, *, profile_name: str, emails: list[str]) -> str:
    """Kiểm tra hoặc mở Project hợp lệ; báo rõ lỗi nếu FLOW_PROJECT_URL bị 404 (lệch tài khoản)."""
    url = page.url
    if "/404" in url:
        emails_str = ", ".join(emails) or "chưa rõ email"
        raise RuntimeError(
            f"WRONG_ACCOUNT_OR_PROJECT_404: Link Project bị 404 trên profile '{profile_name}' ({emails_str}). "
            "Hãy gọi flow_image_profile_list() để chọn đúng profile hoặc flow_image_login(profile='ten_moi') để đăng nhập tài khoản sở hữu Project."
        )
    if "/project/" in url:
        return url

    target_url = _target_flow_url(profile_name)
    if "/project/" in target_url:
        page.goto(target_url, wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        url = page.url
        if "/404" in url:
            emails_str = ", ".join(emails) or "chưa rõ email"
            raise RuntimeError(
                f"WRONG_ACCOUNT_OR_PROJECT_404: Link Project cấu hình bị 404 trên profile '{profile_name}' ({emails_str}). "
                "Hãy chọn đúng profile hoặc tạo profile mới để đăng nhập tài khoản sở hữu Project."
            )
        return url

    # Khi người dùng không cấu hình cứng FLOW_PROJECT_URL, tự mở Project đầu tiên trên trang chủ tài khoản hiện tại.
    page.goto(in_english_url(FLOW_URL), wait_until="domcontentloaded")
    page.wait_for_timeout(2500)
    url = page.url
    if "accounts.google.com" in url or "/about" in url:
        return url

    first_proj = page.locator('a[href*="/project/"]').first
    if first_proj.count() > 0 and first_proj.is_visible():
        first_proj.click()
        page.wait_for_timeout(3000)
        return page.url

    return page.url


def quote_flow_credits(params: dict[str, Any]) -> dict[str, Any]:
    """Mở bảng cài đặt Flow, áp thông số và đọc báo giá credits trực tiếp mà KHÔNG bấm tạo."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Chưa cài playwright Python. Chạy: pip install playwright") from exc

    profile_name = str(params.get("profile") or "")
    cdp_port = int(params.get("cdp_port") or 0)
    status = launch_flow_chrome(cdp_port=cdp_port, profile=profile_name)
    if not status.get("cdpUp"):
        raise RuntimeError("Không thể kết nối Chrome CDP cho Google Flow.")
    active_port = int(status.get("cdpPort") or CDP_PORT)
    active_profile = str(status.get("profile") or "default")
    active_emails = list(status.get("emails") or [])

    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{active_port}")
        context = browser.contexts[0]
        page = next((p for p in context.pages if "flow.google.com" in p.url), None)
        if page is None:
            page = context.new_page()
            page.goto(_target_flow_url(active_profile), wait_until="domcontentloaded")
            page.wait_for_timeout(1500)

        url = _ensure_project_open(page, profile_name=active_profile, emails=active_emails)
        if "accounts.google.com" in url or "/about" in url:
            raise PermissionError(
                f"AUTH_REQUIRED: Chưa đăng nhập Google Flow trên profile '{active_profile}'."
            )
        if "/project/" not in url:
            raise RuntimeError("NO_PROJECT_OPEN: Hãy mở 1 Project trên Google Flow trước.")

        settings_btn = _ensure_direct_composer(page)
        quoted = _apply_flow_settings(page, settings_btn, params)
        max_credits = params.get("max_credits")
        within_budget = True if (quoted is None or max_credits is None) else (quoted <= int(max_credits))
        return {
            "ok": True,
            "type": "video" if str(params.get("type") or "image").lower() == "video" else "image",
            "profile": active_profile,
            "quotedCredits": quoted,
            "maxCredits": int(max_credits) if max_credits is not None else None,
            "withinBudget": within_budget,
        }


def _run_flow_generation(params: dict[str, Any]) -> list[str]:
    """Chạy tự động hóa tạo Ảnh (0 credits) hoặc Video (có kiểm soát live credit quote) trên Google Flow."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Chưa cài playwright Python. Chạy: pip install playwright") from exc

    media_type = "video" if str(params.get("type") or "image").lower() == "video" else "image"
    profile_name = str(params.get("profile") or "")
    cdp_port = int(params.get("cdp_port") or 0)
    status = launch_flow_chrome(cdp_port=cdp_port, profile=profile_name)
    if not status.get("cdpUp"):
        raise RuntimeError("Không thể kết nối Chrome CDP cho Google Flow.")
    active_port = int(status.get("cdpPort") or CDP_PORT)
    active_profile = str(status.get("profile") or "default")
    active_emails = list(status.get("emails") or [])

    out_dir = Path(str(params.get("output_dir") or DEFAULT_OUTPUT_DIR)).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    FLOW_DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

    variants = max(1, min(4, int(params.get("variants") or 1)))
    final_prompt, char_refs = build_flow_prompt(
        str(params.get("prompt") or ""),
        character_id=str(params.get("character_id") or ""),
        background_mode=str(params.get("background_mode") or "none"),
        no_text=bool(params.get("no_text", True)),
        store_path=params.get("store_path"),
    )
    first_frame = str(params.get("first_frame") or "").strip()
    last_frame = str(params.get("last_frame") or "").strip()
    explicit_refs = [str(p) for p in (params.get("reference_images") or []) if str(p).strip()]
    all_refs = explicit_refs if explicit_refs else char_refs

    default_prefix = "flow_vid" if media_type == "video" else "flow_img"
    raw_stem = str(params.get("file_stem") or f"{default_prefix}_{int(time.time())}")
    stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", raw_stem).strip("_") or default_prefix
    max_credits = params.get("max_credits")
    max_retries = max(0, int(params.get("retries", 1)))

    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{active_port}")
        context = browser.contexts[0]
        pages = context.pages
        page = next((p for p in pages if "flow.google.com" in p.url), None)
        if page is None:
            page = context.new_page()
            page.goto(_target_flow_url(active_profile), wait_until="domcontentloaded")
            page.wait_for_timeout(1500)

        url = _ensure_project_open(page, profile_name=active_profile, emails=active_emails)
        if "accounts.google.com" in url or "/about" in url:
            raise PermissionError(
                f"AUTH_REQUIRED: Chưa đăng nhập Google Flow trên profile '{active_profile}' ({status.get('profileDir')}). "
                "Vui lòng đăng nhập 1 lần trên cửa sổ Chrome vừa mở."
            )
        if "/project/" not in url:
            raise RuntimeError(
                "NO_PROJECT_OPEN: Hãy mở hoặc tạo một Project trên cửa sổ Google Flow Chrome trước khi tạo."
            )

        settings_btn = _ensure_direct_composer(page)
        quoted_credits = _apply_flow_settings(page, settings_btn, params)
        params["_quotedCredits"] = quoted_credits

        if max_credits is not None and quoted_credits is not None and quoted_credits > int(max_credits):
            raise RuntimeError(
                f"CREDIT_LIMIT_EXCEEDED: Báo giá thực tế của Google Flow là {quoted_credits} credits, "
                f"vượt quá trần max_credits={int(max_credits)}. Đã hủy trước khi bấm tạo (0 credits bị trừ)."
            )

        # Gắn ảnh nguồn (Frames cho Video hoặc Reference/Ingredients).
        if media_type == "video" and (first_frame or last_frame):
            _attach_video_frames(page, first_frame=first_frame, last_frame=last_frame)
        elif all_refs:
            _upload_reference_images(page, all_refs)

        # Nhập prompt vào khung .ProseMirror trên một dòng duy nhất.
        box = page.locator(".ProseMirror:visible").first
        box.click()
        page.keyboard.press("Control+a")
        page.keyboard.press("Delete")
        page.keyboard.type(re.sub(r"\s*\n+\s*", " ", final_prompt).strip(), delay=6)
        page.wait_for_timeout(400)

        before_ids = set(
            page.evaluate(
                """() => [...document.querySelectorAll('flow-grid-tile-container')]
                .map(t => t.querySelector('img[data-media-id], video[data-media-id]')?.getAttribute('data-media-id')
                    || ('title:' + (t.getAttribute('aria-label') || '')))
                .filter(Boolean)"""
            )
        )

        start_btn = page.locator(
            'button.generate-icon-button:visible, button[aria-label="Start generation"]:visible, button[aria-label="Bắt đầu tạo"]:visible'
        ).first
        if not start_btn.is_enabled():
            raise RuntimeError("Nút Start generation đang bị khóa; kiểm tra lại prompt hoặc số dư credits trên Flow.")
        start_btn.click()

        timeout_s = 720 if media_type == "video" else 180
        deadline = time.time() + timeout_s
        picked_ids: list[str] = []
        retries_used = 0
        while time.time() < deadline:
            page.wait_for_timeout(2000)
            has_err, err_msg = _inspect_new_error_tile(page, before_ids)
            if has_err:
                if _POLICY_ERROR_RE.search(err_msg):
                    raise RuntimeError(f"POLICY_REFUSAL: {err_msg}")
                if retries_used < max_retries and _retry_first_error_tile(page):
                    retries_used += 1
                    continue
                raise RuntimeError(f"FLOW_GENERATION_FAILED: {err_msg or 'Google Flow báo lỗi tạo thất bại.'}")

            tiles = page.evaluate(
                """() => [...document.querySelectorAll('flow-grid-tile-container')].map(t => {
                    const m = t.querySelector('img[data-media-id], video[data-media-id]');
                    const id = m?.getAttribute('data-media-id') || ('title:' + (t.getAttribute('aria-label') || ''));
                    const isVideo = Boolean(t.querySelector('flow-video-tile'));
                    const txt = t.innerText || '';
                    const hasMedia = Boolean(t.querySelector('img[src], video[src], video source'));
                    const busy = /\\d+%/.test(txt) || !hasMedia;
                    return { id, isVideo, busy };
                })"""
            )
            fresh = [
                t["id"]
                for t in tiles
                if t.get("id")
                and t["id"] not in before_ids
                and not t.get("busy")
                and (t.get("isVideo") if media_type == "video" else not t.get("isVideo"))
            ]
            if len(fresh) >= variants:
                picked_ids = fresh[:variants]
                break

        if not picked_ids:
            raise TimeoutError(f"Hết thời gian chờ Google Flow hoàn tất tạo {media_type} ({timeout_s}s).")

        cdp = context.new_cdp_session(page)
        cdp.send(
            "Browser.setDownloadBehavior",
            {"behavior": "allowAndName", "downloadPath": str(FLOW_DOWNLOAD_DIR), "eventsEnabled": True},
        )
        saved_files: list[str] = []
        download_quality = str(params.get("download_quality") or "original").strip().lower()
        for idx, handle in enumerate(picked_ids, start=1):
            before_files = {p.name for p in FLOW_DOWNLOAD_DIR.iterdir() if p.is_file()}
            _clear_backdrops(page)

            if handle.startswith("title:"):
                tile = page.locator(f'flow-grid-tile-container[aria-label="{handle[6:]}"]').first
            else:
                tile = page.locator(f'flow-grid-tile-container:has([data-media-id="{handle}"])').first
            tile.scroll_into_view_if_needed()
            tile.hover()
            page.wait_for_timeout(400)

            more_btn = tile.get_by_role("button", name=flow_selector_pattern("more_options")).first
            if more_btn.count() == 0:
                more_btn = tile.locator("button.mat-mdc-menu-trigger").first
            more_btn.click()

            dl_item = page.get_by_role("menuitem", name=flow_selector_pattern("download")).first
            dl_item.click()
            page.wait_for_timeout(400)

            quality_key = "upscale_2k" if download_quality in ("2k", "1080p", "upscale") else "original"
            q_item = page.get_by_role("menuitem", name=flow_selector_pattern(quality_key)).first
            if q_item.count() > 0 and q_item.is_visible():
                q_item.click()
            else:
                orig_item = page.get_by_role("menuitem", name=flow_selector_pattern("original")).first
                if orig_item.count() > 0 and orig_item.is_visible():
                    orig_item.click()

            arrived: Path | None = None
            dl_deadline = time.time() + 180
            while time.time() < dl_deadline:
                page.wait_for_timeout(300)
                new_items = [
                    p
                    for p in FLOW_DOWNLOAD_DIR.iterdir()
                    if p.is_file() and p.name not in before_files and not p.name.endswith(".crdownload")
                ]
                if new_items and new_items[0].stat().st_size > 0:
                    arrived = new_items[0]
                    break
            if arrived is None:
                raise TimeoutError(f"Không nhận được file {media_type} tải về từ Google Flow.")

            ext = detect_extension_by_magic_bytes(arrived)
            take_stem = f"{stem}-v{idx}" if len(picked_ids) > 1 else stem
            if ext == ".zip":
                saved_files.extend(unpack_flow_takes(arrived, out_dir, take_stem))
                arrived.unlink(missing_ok=True)
            else:
                dest = out_dir / f"{take_stem}{ext}"
                shutil.move(str(arrived), str(dest))
                saved_files.append(str(dest))

        should_close = (
            bool(params["auto_close"])
            if params.get("auto_close") is not None
            else get_auto_close()
        )
        if should_close:
            try:
                browser_cdp = browser.new_browser_cdp_session()
                browser_cdp.send("Browser.close")
            except Exception:
                pass
        return saved_files


def list_project_assets(profile: str = "", cdp_port: int = 0) -> dict[str, Any]:
    """Liệt kê các ảnh và video hiện có trong Project Google Flow (dùng lại qua asset:<tên>)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Chưa cài playwright Python. Chạy: pip install playwright") from exc

    status = inspect_flow_auth_status(cdp_port=cdp_port, profile=profile)
    if not status.get("cdpUp") or not status.get("projectOpen"):
        return {
            "ok": False,
            "assets": [],
            "error": "Cần mở Chrome Google Flow vào 1 Project trước khi liệt kê tài sản.",
            "status": status,
        }

    active_port = int(status.get("cdpPort") or CDP_PORT)
    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{active_port}")
        context = browser.contexts[0]
        page = next((p for p in context.pages if "flow.google.com" in p.url), None)
        if page is None:
            return {"ok": False, "assets": [], "error": "Không tìm thấy tab Google Flow."}

        _scroll_grid_to_top(page)
        items = page.evaluate(
            """() => [...document.querySelectorAll('flow-grid-tile-container')].map(t => {
                const m = t.querySelector('img[data-media-id], video[data-media-id]');
                const id = m?.getAttribute('data-media-id') || '';
                const name = (t.getAttribute('aria-label') || '').trim();
                const kind = t.querySelector('flow-video-tile') ? 'video' : 'image';
                const hasError = Boolean(t.querySelector('flow-error-tile'));
                return { id, name, kind, hasError, ref: name ? ('asset:' + name) : '' };
            }).filter(x => !x.hasError && (x.id || x.name))"""
        )
        return {"ok": True, "profile": status.get("profile"), "assets": items}


def download_project_asset(
    asset_name: str,
    *,
    output_dir: str = "",
    file_stem: str = "",
    download_quality: str = "original",
    profile: str = "",
    cdp_port: int = 0,
) -> dict[str, Any]:
    """Tải lại miễn phí ảnh/video đã có trong Project Google Flow (hỗ trợ bản gốc hoặc upscale 2K/1080p)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Chưa cài playwright Python. Chạy: pip install playwright") from exc

    clean_name = asset_name[len(ASSET_PREFIX) :].strip() if asset_name.startswith(ASSET_PREFIX) else asset_name.strip()
    if not clean_name:
        raise ValueError("asset_name không được để trống.")

    status = inspect_flow_auth_status(cdp_port=cdp_port, profile=profile)
    if not status.get("cdpUp") or not status.get("projectOpen"):
        raise RuntimeError("Cần mở Chrome Google Flow vào 1 Project trước khi tải tài sản.")

    out_dir = Path(output_dir or DEFAULT_OUTPUT_DIR).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    FLOW_DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", (file_stem or clean_name).strip()).strip("_") or "flow_asset"

    active_port = int(status.get("cdpPort") or CDP_PORT)
    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{active_port}")
        context = browser.contexts[0]
        page = next((p for p in context.pages if "flow.google.com" in p.url), None)
        if page is None:
            raise RuntimeError("Không tìm thấy tab Google Flow.")

        cdp = context.new_cdp_session(page)
        cdp.send(
            "Browser.setDownloadBehavior",
            {"behavior": "allowAndName", "downloadPath": str(FLOW_DOWNLOAD_DIR), "eventsEnabled": True},
        )
        before_files = {p.name for p in FLOW_DOWNLOAD_DIR.iterdir() if p.is_file()}
        _clear_backdrops(page)

        escaped = clean_name.replace('"', '\\"')
        tile = page.locator(
            f'flow-grid-tile-container[aria-label="{escaped}"], flow-grid-tile-container:has([data-media-id="{escaped}"])'
        ).first
        if tile.count() == 0:
            raise RuntimeError(f"Không tìm thấy tài sản '{clean_name}' trong Project hiện tại.")

        tile.scroll_into_view_if_needed()
        tile.hover()
        page.wait_for_timeout(400)

        more_btn = tile.get_by_role("button", name=flow_selector_pattern("more_options")).first
        if more_btn.count() == 0:
            more_btn = tile.locator("button.mat-mdc-menu-trigger").first
        more_btn.click()

        dl_item = page.get_by_role("menuitem", name=flow_selector_pattern("download")).first
        dl_item.click()
        page.wait_for_timeout(400)

        q_key = "upscale_2k" if download_quality.strip().lower() in ("2k", "1080p", "upscale") else "original"
        q_item = page.get_by_role("menuitem", name=flow_selector_pattern(q_key)).first
        if q_item.count() > 0 and q_item.is_visible():
            q_item.click()
        else:
            orig_item = page.get_by_role("menuitem", name=flow_selector_pattern("original")).first
            if orig_item.count() > 0 and orig_item.is_visible():
                orig_item.click()

        arrived: Path | None = None
        deadline = time.time() + 180
        while time.time() < deadline:
            page.wait_for_timeout(300)
            new_items = [
                p
                for p in FLOW_DOWNLOAD_DIR.iterdir()
                if p.is_file() and p.name not in before_files and not p.name.endswith(".crdownload")
            ]
            if new_items and new_items[0].stat().st_size > 0:
                arrived = new_items[0]
                break
        if arrived is None:
            raise TimeoutError(f"Hết thời gian chờ tải tài sản '{clean_name}' từ Google Flow.")

        ext = detect_extension_by_magic_bytes(arrived)
        saved_files: list[str] = []
        if ext == ".zip":
            saved_files.extend(unpack_flow_takes(arrived, out_dir, stem))
            arrived.unlink(missing_ok=True)
        else:
            dest = out_dir / f"{stem}{ext}"
            shutil.move(str(arrived), str(dest))
            saved_files.append(str(dest))
        return {"ok": True, "asset": clean_name, "files": saved_files}


_run_flow_image_generation = _run_flow_generation


class FlowJobManager:
    """Quản lý hàng đợi job tạo ảnh bất đồng bộ cho Google Flow."""

    def __init__(
        self,
        *,
        runner: Callable[[dict[str, Any]], list[str]] | None = None,
        cooldown_path: str | Path | None = None,
        min_jitter_s: float = 0.0,
        max_jitter_s: float = 0.0,
    ) -> None:
        self._runner = runner or _run_flow_image_generation
        self._cooldown_path = cooldown_path
        self._min_jitter = min_jitter_s
        self._max_jitter = max_jitter_s
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="flow-img-job")

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def list_jobs(self) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(j) for j in reversed(list(self._jobs.values()))]

    def submit(self, params: dict[str, Any], *, wait: bool = True) -> dict[str, Any]:
        cooldown = get_cooldown_status(self._cooldown_path)
        if cooldown["active"]:
            raise RuntimeError(
                f"Đang trong thời gian nghỉ tránh giới hạn Flow ({cooldown['remainingSeconds']}s còn lại)."
            )

        job_id = str(uuid.uuid4())[:8]
        record: dict[str, Any] = {
            "id": job_id,
            "type": "video" if str(params.get("type") or "image").lower() == "video" else "image",
            "status": "queued",
            "prompt": str(params.get("prompt") or ""),
            "quotedCredits": None,
            "files": [],
            "error": None,
            "createdAt": int(time.time() * 1000),
            "finishedAt": None,
        }
        with self._lock:
            self._jobs[job_id] = record

        def _execute() -> dict[str, Any]:
            with self._lock:
                self._jobs[job_id]["status"] = "running"
            try:
                if self._max_jitter > 0:
                    time.sleep(random.uniform(self._min_jitter, self._max_jitter))
                files = self._runner(params)
                with self._lock:
                    self._jobs[job_id]["status"] = "completed"
                    self._jobs[job_id]["quotedCredits"] = params.get("_quotedCredits")
                    self._jobs[job_id]["files"] = files
                    self._jobs[job_id]["finishedAt"] = int(time.time() * 1000)
                    return dict(self._jobs[job_id])
            except Exception as exc:
                msg = str(exc)
                if "unusual" in msg.lower() or "rate" in msg.lower():
                    trigger_cooldown(3600, reason=msg, cooldown_path=self._cooldown_path)
                with self._lock:
                    self._jobs[job_id]["status"] = "failed"
                    self._jobs[job_id]["error"] = msg
                    self._jobs[job_id]["finishedAt"] = int(time.time() * 1000)
                    return dict(self._jobs[job_id])

        future = self._executor.submit(_execute)
        if wait:
            return future.result()
        return self.get(job_id) or record


DEFAULT_JOB_MANAGER = FlowJobManager()
