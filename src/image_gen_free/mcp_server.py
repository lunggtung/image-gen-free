"""Máy chủ FastMCP (stdio) + MCP App UI Panel cho Ảnh miễn phí & Video Google Flow."""

from __future__ import annotations

import os
from importlib import resources
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from .flow_bridge import (
    DEFAULT_JOB_MANAGER,
    _set_chrome_window_visibility,
    check_cdp_status,
    close_flow_chrome,
    download_project_asset,
    export_flow_session,
    get_auto_close,
    get_cooldown_status,
    get_hide_chrome,
    get_low_ram,
    import_flow_session,
    inspect_flow_auth_status,
    launch_flow_chrome,
    list_characters,
    list_profiles,
    list_project_assets,
    login_flow,
    quote_flow_credits,
    read_account_credits,
    resolve_profile,
    set_active_profile,
    set_auto_close,
    set_hide_chrome,
    set_low_ram,
    set_profile_project_url,
    upsert_character,
)
from .techniques import apply_technique_to_prompt, list_techniques

APP_URI = "ui://image-gen-free/panel.html"

PANE_META = {
    "ui": {"resourceUri": APP_URI},
    "com.google.antigravity/ui": {
        "entrypoints": [
            {"type": "aux_pane", "title": "Image Gen Free"},
            {"type": "global", "title": "Image Gen Free"},
        ]
    },
}
APP_ONLY_META = {"ui": {"visibility": ["app"]}}

mcp = FastMCP("image-gen-free")


def _build_panel_state() -> dict[str, Any]:
    active_name, _, _ = resolve_profile()
    session = inspect_flow_auth_status(profile=active_name)
    session["cooldown"] = get_cooldown_status()
    return {
        "ok": True,
        "activeProfile": active_name,
        "hideChrome": get_hide_chrome(),
        "autoClose": get_auto_close(),
        "lowRam": get_low_ram(),
        "profiles": list_profiles(),
        "session": session,
    }


def load_panel_html() -> str:
    """Đọc file HTML đơn tự chứa từ biến môi trường override hoặc từ package data đã đóng gói."""
    override = os.environ.get("IMAGE_GEN_FREE_APP_HTML", "").strip()
    if override:
        custom_path = Path(override)
        if custom_path.is_file():
            return custom_path.read_text(encoding="utf-8")

    try:
        bundled = resources.files("image_gen_free").joinpath("assets/panel.html")
        if bundled.is_file():
            return bundled.read_text(encoding="utf-8")
    except (FileNotFoundError, ModuleNotFoundError, OSError):
        pass

    return (
        "<!doctype html><html><body style='font-family:sans-serif;padding:16px'>"
        "<h3>Chưa tìm thấy giao diện Image Gen Free</h3>"
        "<p>Chạy <code>pnpm build</code> trong thư mục <code>ui/</code> rồi copy sang <code>src/image_gen_free/assets/panel.html</code>.</p>"
        "</body></html>"
    )


@mcp.resource(
    APP_URI,
    name="Image Gen Free Panel",
    description="Giao diện quản lý Chrome Profile, đăng nhập Google Flow, tạo ảnh miễn phí và video có kiểm soát credits.",
    mime_type="text/html;profile=mcp-app",
    meta={"ui": {"prefersBorder": False}},
)
def panel_html() -> str:
    """Trả về file HTML đơn tự chứa (bundled MCP App) cho các MCP Host hỗ trợ ext-apps."""
    return load_panel_html()


@mcp.tool(
    name="open_image_gen_panel",
    title="Image Gen Free",
    description="Mở giao diện quản lý Chrome Profile, đăng nhập Google Flow, tạo ảnh miễn phí và video.",
    meta=PANE_META,
)
def open_image_gen_panel() -> dict[str, Any]:
    """Entrypoint MCP App cho side pane, sidebar và inline trong chat."""
    return _build_panel_state()


@mcp.tool(meta=APP_ONLY_META)
def app_get_panel_state() -> dict[str, Any]:
    """Lấy trạng thái mới nhất của danh sách profile và phiên Google Flow cho giao diện MCP App."""
    return _build_panel_state()


@mcp.tool(meta=APP_ONLY_META)
def app_select_profile(profile: str) -> dict[str, Any]:
    """Chuyển profile Chrome đang hoạt động từ giao diện MCP App."""
    set_active_profile(profile)
    return _build_panel_state()


@mcp.tool(meta=APP_ONLY_META)
def app_save_profile_project_url(profile: str, project_url: str = "") -> dict[str, Any]:
    """Lưu hoặc xóa Google Flow Project URL gắn riêng cho từng profile từ giao diện MCP App."""
    set_profile_project_url(profile, project_url)
    return _build_panel_state()


@mcp.tool(meta=APP_ONLY_META)
def app_set_hide_chrome(hidden: bool) -> dict[str, Any]:
    """Bật/tắt chế độ ẩn cửa sổ Chrome khi tạo ảnh/video; tự di chuyển luôn cửa sổ đang chạy nếu có."""
    set_hide_chrome(hidden)
    active_name, _, port = resolve_profile()
    if check_cdp_status(cdp_port=port, profile=active_name).get("cdpUp"):
        _set_chrome_window_visibility(port, hidden=hidden)
    return _build_panel_state()


@mcp.tool()
def flow_configure(
    active_profile: str = "",
    project_url: str | None = None,
    hide_chrome: bool | None = None,
    auto_close: bool | None = None,
    low_ram: bool | None = None,
    close_chrome: bool = False,
    profile: str = "",
) -> dict[str, Any]:
    """Cấu hình toàn bộ plugin bằng AI Agent: chuyển profile, lưu Project URL, bật/tắt ẩn cửa sổ Chrome, Low-RAM, Auto-Close và đóng Chrome."""
    target_profile = active_profile.strip() or profile.strip()
    if active_profile.strip():
        set_active_profile(active_profile.strip())

    eff_profile, _, eff_port = resolve_profile(target_profile)

    if project_url is not None:
        set_profile_project_url(eff_profile, project_url)
    if hide_chrome is not None:
        set_hide_chrome(hide_chrome)
        if check_cdp_status(cdp_port=eff_port, profile=eff_profile).get("cdpUp"):
            _set_chrome_window_visibility(eff_port, hidden=hide_chrome)
    if auto_close is not None:
        set_auto_close(auto_close)
    if low_ram is not None:
        set_low_ram(low_ram)

    close_result: dict[str, Any] | None = None
    if close_chrome:
        close_result = close_flow_chrome(cdp_port=eff_port, profile=eff_profile)

    state = _build_panel_state()
    if close_result is not None:
        state["closeResult"] = close_result
    return state


@mcp.tool()
def flow_image_profile_list() -> dict[str, Any]:
    """Liệt kê toàn bộ Chrome profile khả dụng kèm email Google đã đăng nhập, cổng CDP và trạng thái active."""
    return {"ok": True, "profiles": list_profiles()}


@mcp.tool()
def flow_image_session_status(
    profile: str = "",
    cdp_port: int = 0,
    launch: bool = False,
) -> dict[str, Any]:
    """Kiểm tra trạng thái phiên Google Flow (Chrome CDP, email, đăng nhập, Project, cooldown) của profile chỉ định hoặc profile active."""
    if launch:
        launch_flow_chrome(cdp_port=cdp_port, profile=profile)
    status = inspect_flow_auth_status(cdp_port=cdp_port, profile=profile)
    status["cooldown"] = get_cooldown_status()
    status["ok"] = True
    return status


@mcp.tool()
def flow_account_credits(profile: str = "", cdp_port: int = 0) -> dict[str, Any]:
    """Đọc số dư credits thực tế và gói tài khoản trực tiếp từ UI Google Flow (0 credits, không hardcode)."""
    return read_account_credits(profile=profile, cdp_port=cdp_port)


@mcp.tool()
def flow_export_session(
    output_path: str = "",
    profile: str = "",
    cdp_port: int = 0,
) -> dict[str, Any]:
    """Xuất cookie phiên Google Flow (storage_state JSON) ra file để chuyển sang VPS/máy khác (không in raw cookie ra chat)."""
    return export_flow_session(output_path=output_path, profile=profile, cdp_port=cdp_port)


@mcp.tool()
def flow_import_session(
    session_path: str,
    profile: str = "",
    cdp_port: int = 0,
) -> dict[str, Any]:
    """Nạp file session.json vào profile Chrome trên VPS/máy mới hoàn toàn tự động qua MCP/CLI mà không cần mở VNC."""
    return import_flow_session(session_path=session_path, profile=profile, cdp_port=cdp_port)


@mcp.tool()
def flow_image_login(
    profile: str = "",
    cdp_port: int = 0,
    wait_for_login: bool = False,
    timeout_seconds: int = 180,
) -> dict[str, Any]:
    """Chọn profile có sẵn hoặc tự tạo profile mới (truyền tên vào `profile`) rồi mở Chrome Google Flow để đăng nhập 1 chạm."""
    result = login_flow(
        cdp_port=cdp_port,
        profile=profile,
        wait_for_login=wait_for_login,
        timeout_seconds=timeout_seconds,
    )
    result["cooldown"] = get_cooldown_status()
    return result


@mcp.tool()
def flow_techniques_list(category: str = "") -> dict[str, Any]:
    """Liệt kê 39 kỹ thuật điện ảnh & nhiếp ảnh chuẩn cho Google Flow (lọc theo category: camera, product, transition, image)."""
    return {"ok": True, "techniques": list_techniques(category)}


@mcp.tool()
def flow_image_generate(
    prompt: str,
    aspect_ratio: str = "1:1",
    variants: int = 1,
    output_dir: str = "",
    file_stem: str = "",
    reference_images: list[str] | None = None,
    character_id: str = "",
    background_mode: str = "none",
    model: str = "latest",
    technique: str = "",
    download_quality: str = "original",
    no_text: bool = True,
    wait: bool = True,
    auto_close: bool | None = None,
    profile: str = "",
    cdp_port: int = 0,
) -> dict[str, Any]:
    """Sinh ảnh miễn phí (0 credits) bằng Google Flow. Hỗ trợ tách nền PNG transparent, 9 preset ảnh, model mới nhất và ảnh tham chiếu/asset:<tên>."""
    final_prompt = apply_technique_to_prompt(prompt, technique)
    params: dict[str, Any] = {
        "type": "image",
        "prompt": final_prompt,
        "aspect_ratio": aspect_ratio,
        "variants": variants,
        "output_dir": output_dir,
        "file_stem": file_stem,
        "reference_images": reference_images or [],
        "character_id": character_id,
        "background_mode": background_mode,
        "model": model,
        "download_quality": download_quality,
        "no_text": no_text,
        "auto_close": auto_close,
        "profile": profile,
        "cdp_port": cdp_port,
    }
    job = DEFAULT_JOB_MANAGER.submit(params, wait=wait)
    return {"ok": job.get("status") != "failed", "job": job}


@mcp.tool()
def flow_video_generate(
    prompt: str,
    aspect_ratio: str = "16:9",
    duration: int = 0,
    resolution: str = "720p",
    model: str = "Omni",
    variants: int = 1,
    first_frame: str = "",
    last_frame: str = "",
    reference_images: list[str] | None = None,
    character_id: str = "",
    technique: str = "",
    max_credits: int = 25,
    dry_run_quote: bool = False,
    output_dir: str = "",
    file_stem: str = "",
    download_quality: str = "original",
    no_text: bool = True,
    wait: bool = False,
    auto_close: bool | None = None,
    profile: str = "",
    cdp_port: int = 0,
) -> dict[str, Any]:
    """Sinh Video bằng Google Flow (CÓ TÍNH CREDITS). Đặt dry_run_quote=True để đọc báo giá credits thật trước khi bấm tạo; luôn khóa trần max_credits."""
    final_prompt = apply_technique_to_prompt(prompt, technique)
    params: dict[str, Any] = {
        "type": "video",
        "prompt": final_prompt,
        "aspect_ratio": aspect_ratio,
        "duration": duration,
        "resolution": resolution,
        "model": model,
        "variants": variants,
        "first_frame": first_frame,
        "last_frame": last_frame,
        "reference_images": reference_images or [],
        "character_id": character_id,
        "background_mode": "none",
        "max_credits": max_credits,
        "output_dir": output_dir,
        "file_stem": file_stem,
        "download_quality": download_quality,
        "no_text": no_text,
        "auto_close": auto_close,
        "profile": profile,
        "cdp_port": cdp_port,
    }
    if dry_run_quote:
        return quote_flow_credits(params)
    job = DEFAULT_JOB_MANAGER.submit(params, wait=wait)
    return {"ok": job.get("status") != "failed", "job": job}


@mcp.tool()
def flow_project_assets(profile: str = "", cdp_port: int = 0) -> dict[str, Any]:
    """Liệt kê ảnh và video đang có sẵn trong Project Google Flow (tái sử dụng bằng asset:<tên>)."""
    return list_project_assets(profile=profile, cdp_port=cdp_port)


@mcp.tool()
def flow_download_asset(
    asset_name: str,
    output_dir: str = "",
    file_stem: str = "",
    download_quality: str = "original",
    profile: str = "",
    cdp_port: int = 0,
) -> dict[str, Any]:
    """Tải lại miễn phí ảnh/video đã có trong Project Google Flow (hỗ trợ bản gốc hoặc upscale 2K/1080p)."""
    return download_project_asset(
        asset_name,
        output_dir=output_dir,
        file_stem=file_stem,
        download_quality=download_quality,
        profile=profile,
        cdp_port=cdp_port,
    )


@mcp.tool()
def flow_image_job_status(job_id: str = "") -> dict[str, Any]:
    """Tra cứu trạng thái job sinh ảnh/video Google Flow theo job_id, hoặc liệt kê các job gần nhất."""
    if job_id.strip():
        job = DEFAULT_JOB_MANAGER.get(job_id.strip())
        if not job:
            return {"ok": False, "error": f"Không tìm thấy job '{job_id}'."}
        return {"ok": True, "job": job}
    return {"ok": True, "jobs": DEFAULT_JOB_MANAGER.list_jobs()}


@mcp.tool()
def flow_image_character_upsert(
    character_id: str,
    name: str,
    description: str,
    reference_images: list[str] | None = None,
    background_mode: str = "none",
    store_path: str | None = None,
) -> dict[str, Any]:
    """Lưu hoặc cập nhật hồ sơ khóa nhân vật/phong cách (Character Lock) để tái sử dụng khi tạo ảnh/video."""
    record = upsert_character(
        character_id,
        name=name,
        description=description,
        reference_images=reference_images,
        background_mode=background_mode,
        store_path=store_path,
    )
    return {"ok": True, "character": record}


@mcp.tool()
def flow_image_character_list(store_path: str | None = None) -> dict[str, Any]:
    """Liệt kê toàn bộ hồ sơ Character Lock đã lưu."""
    return {"ok": True, "characters": list_characters(store_path=store_path)}


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
