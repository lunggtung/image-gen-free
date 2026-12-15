"""Giao diện dòng lệnh (CLI) đa nền tảng cho image-gen-free (Ảnh miễn phí + Video Google Flow)."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .flow_bridge import (
    DEFAULT_JOB_MANAGER,
    close_flow_chrome,
    export_flow_session,
    import_flow_session,
    inspect_flow_auth_status,
    list_profiles,
    list_project_assets,
    login_flow,
    quote_flow_credits,
    read_account_credits,
)
from .mcp_server import main as run_mcp_server
from .techniques import apply_technique_to_prompt, list_techniques
from .web_ui import run_web_ui


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="image-gen-free",
        description="Tạo ảnh miễn phí (0 credits) và video Google Flow (MCP Server, CLI, Web UI).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("mcp", help="Chạy MCP Server (stdio) kèm MCP App UI.")

    p_ui = sub.add_parser("ui", help="Mở giao diện Web UI cục bộ độc lập trên trình duyệt.")
    p_ui.add_argument("--host", default="127.0.0.1", help="Địa chỉ bind (mặc định 127.0.0.1).")
    p_ui.add_argument("--port", type=int, default=4810, help="Cổng HTTP (mặc định 4810).")
    p_ui.add_argument("--no-browser", action="store_true", help="Không tự mở trình duyệt.")

    sub.add_parser("profiles", help="Liệt kê toàn bộ Chrome profile và email Google đã đăng nhập.")

    p_status = sub.add_parser("status", help="Kiểm tra trạng thái Chrome CDP và đăng nhập Google Flow.")
    p_status.add_argument("--profile", default="", help="Tên profile muốn kiểm tra.")

    p_credits = sub.add_parser("credits", help="Đọc số dư credits thực tế và gói tài khoản từ Google Flow.")
    p_credits.add_argument("--profile", default="", help="Tên profile muốn đọc credits.")

    p_assets = sub.add_parser("assets", help="Liệt kê ảnh/video hiện có trong Project Google Flow.")
    p_assets.add_argument("--profile", default="", help="Tên profile muốn kiểm tra.")

    p_tech = sub.add_parser("techniques", help="Liệt kê 39 kỹ thuật camera/product/transition/image.")
    p_tech.add_argument(
        "--category",
        default="",
        choices=["", "camera", "product", "transition", "image"],
        help="Lọc theo nhóm kỹ thuật.",
    )

    p_login = sub.add_parser("login", help="Mở Chrome Google Flow để đăng nhập (hoặc tạo profile mới).")
    p_login.add_argument("--profile", default="", help="Tên profile có sẵn hoặc tên mới để tạo.")
    p_login.add_argument("--wait", action="store_true", help="Chờ tới khi đăng nhập và mở Project xong.")

    p_close = sub.add_parser("close", help="Đóng sạch Chrome CDP để lưu cookie và giải phóng RAM (hữu ích trên VPS).")
    p_close.add_argument("--profile", default="", help="Tên profile muốn đóng Chrome.")

    p_exp = sub.add_parser("export-session", help="Xuất cookie phiên Google Flow ra file session.json để mang lên VPS.")
    p_exp.add_argument("--out", default="", help="Đường dẫn file JSON đầu ra.")
    p_exp.add_argument("--profile", default="", help="Tên profile muốn xuất phiên.")

    p_imp = sub.add_parser("import-session", help="Nạp file session.json vào profile Chrome trên VPS không cần VNC.")
    p_imp.add_argument("session_file", help="Đường dẫn file session.json đã xuất.")
    p_imp.add_argument("--profile", default="", help="Tên profile đích trên VPS.")

    p_gen = sub.add_parser("gen", help="Tạo ảnh miễn phí (0 credits) bằng Google Flow.")
    p_gen.add_argument("prompt", help="Mô tả ảnh cần tạo.")
    p_gen.add_argument("--aspect", default="1:1", help="Tỉ lệ khung hình: 1:1, 16:9, 9:16, 4:3, 3:4.")
    p_gen.add_argument(
        "--bg",
        default="none",
        choices=["none", "transparent", "white", "green", "magenta"],
        help="Chế độ nền (dùng 'transparent' để model tự tách nền PNG alpha).",
    )
    p_gen.add_argument("--model", default="latest", help="Model ảnh (mặc định 'latest' = Nano Banana mới nhất).")
    p_gen.add_argument("--technique", default="", help="Mã kỹ thuật ảnh (xem bằng lệnh techniques --category image).")
    p_gen.add_argument("--variants", type=int, default=1, help="Số biến thể (1..4).")
    p_gen.add_argument("--out", default="", help="Thư mục lưu ảnh đầu ra.")
    p_gen.add_argument("--stem", default="", help="Tên gốc của file ảnh đầu ra.")
    p_gen.add_argument("--ref", action="append", default=[], help="Đường dẫn ảnh tham chiếu hoặc asset:<tên>.")
    p_gen.add_argument("--profile", default="", help="Tên profile Chrome muốn dùng.")
    p_gen.add_argument("--auto-close", action="store_true", help="Tự đóng Chrome sau khi tải xong để giải phóng RAM.")

    p_vid = sub.add_parser("video", help="Tạo video Google Flow (CÓ TÍNH CREDITS; hỗ trợ --quote xem giá trước).")
    p_vid.add_argument("prompt", help="Mô tả cảnh video.")
    p_vid.add_argument("--aspect", default="16:9", help="Tỉ lệ khung hình Video: 16:9 hoặc 9:16.")
    p_vid.add_argument("--duration", type=int, default=0, help="Thời lượng giây (0 = giữ mặc định của model).")
    p_vid.add_argument("--resolution", default="720p", help="Độ phân giải (360p, 720p).")
    p_vid.add_argument("--model", default="Omni", help="Model video (Omni, Veo 3.1 - Lite, Veo 3.1 - Fast/Quality).")
    p_vid.add_argument("--variants", type=int, default=1, help="Số biến thể (1..4).")
    p_vid.add_argument("--first", default="", help="Ảnh khung hình đầu (file cục bộ hoặc asset:<tên>).")
    p_vid.add_argument("--last", default="", help="Ảnh khung hình cuối (file cục bộ hoặc asset:<tên>).")
    p_vid.add_argument("--ref", action="append", default=[], help="Ảnh tham chiếu Ingredients (tối đa 3).")
    p_vid.add_argument("--technique", default="", help="Mã kỹ thuật điện ảnh (xem bằng lệnh techniques).")
    p_vid.add_argument("--max-credits", type=int, default=25, help="Trần credits tối đa cho phép (mặc định 25).")
    p_vid.add_argument("--quote", action="store_true", help="Chỉ đọc báo giá credits trực tiếp từ Flow, KHÔNG bấm tạo.")
    p_vid.add_argument("--out", default="", help="Thư mục lưu video đầu ra.")
    p_vid.add_argument("--stem", default="", help="Tên gốc file video.")
    p_vid.add_argument("--profile", default="", help="Tên profile Chrome muốn dùng.")
    p_vid.add_argument("--auto-close", action="store_true", help="Tự đóng Chrome sau khi tải xong để giải phóng RAM.")

    args = parser.parse_args(argv)

    if args.command == "mcp":
        run_mcp_server()
        return 0
    if args.command == "ui":
        run_web_ui(host=args.host, port=args.port, open_browser=not args.no_browser)
        return 0
    if args.command == "profiles":
        _print_json({"ok": True, "profiles": list_profiles()})
        return 0
    if args.command == "status":
        _print_json({"ok": True, **inspect_flow_auth_status(profile=args.profile)})
        return 0
    if args.command == "credits":
        _print_json(read_account_credits(profile=args.profile))
        return 0
    if args.command == "assets":
        _print_json(list_project_assets(profile=args.profile))
        return 0
    if args.command == "techniques":
        _print_json({"ok": True, "techniques": list_techniques(args.category)})
        return 0
    if args.command == "login":
        _print_json(login_flow(profile=args.profile, wait_for_login=args.wait))
        return 0
    if args.command == "close":
        _print_json(close_flow_chrome(profile=args.profile))
        return 0
    if args.command == "export-session":
        _print_json(export_flow_session(output_path=args.out, profile=args.profile))
        return 0
    if args.command == "import-session":
        _print_json(import_flow_session(session_path=args.session_file, profile=args.profile))
        return 0
    if args.command == "gen":
        final_prompt = apply_technique_to_prompt(args.prompt, args.technique)
        job = DEFAULT_JOB_MANAGER.submit(
            {
                "type": "image",
                "prompt": final_prompt,
                "aspect_ratio": args.aspect,
                "background_mode": args.bg,
                "model": args.model,
                "variants": args.variants,
                "output_dir": args.out,
                "file_stem": args.stem,
                "reference_images": args.ref,
                "profile": args.profile,
                "auto_close": args.auto_close,
                "no_text": True,
            },
            wait=True,
        )
        _print_json({"ok": job.get("status") != "failed", "job": job})
        return 0 if job.get("status") != "failed" else 1
    if args.command == "video":
        final_prompt = apply_technique_to_prompt(args.prompt, args.technique)
        params: dict[str, Any] = {
            "type": "video",
            "prompt": final_prompt,
            "aspect_ratio": args.aspect,
            "duration": args.duration,
            "resolution": args.resolution,
            "model": args.model,
            "variants": args.variants,
            "first_frame": args.first,
            "last_frame": args.last,
            "reference_images": args.ref,
            "max_credits": args.max_credits,
            "output_dir": args.out,
            "file_stem": args.stem,
            "profile": args.profile,
            "auto_close": args.auto_close,
            "no_text": True,
        }
        if args.quote:
            _print_json(quote_flow_credits(params))
            return 0
        job = DEFAULT_JOB_MANAGER.submit(params, wait=True)
        _print_json({"ok": job.get("status") != "failed", "job": job})
        return 0 if job.get("status") != "failed" else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
