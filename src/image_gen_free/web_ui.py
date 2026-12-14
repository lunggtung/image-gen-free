"""Giao diện Web UI cục bộ độc lập (stdlib HTTP server, không cần IDE hay framework ngoài)."""

from __future__ import annotations

import json
import mimetypes
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .flow_bridge import (
    DEFAULT_JOB_MANAGER,
    DEFAULT_OUTPUT_DIR,
    get_cooldown_status,
    inspect_flow_auth_status,
    list_profiles,
    login_flow,
    resolve_profile,
    set_active_profile,
    set_profile_project_url,
)

WEB_UI_HTML = """<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Image Gen Free — Google Flow Studio</title>
  <style>
    :root {
      --bg-1: #0f1217; --bg-2: #171c24; --bg-3: #222936;
      --tx-1: #f3f4f6; --tx-2: #9ca3af;
      --bd-1: rgba(255,255,255,0.12); --bd-2: rgba(255,255,255,0.08);
      --info: #38bdf8; --ok: #34d399; --warn: #fbbf24; --err: #f87171;
    }
    * { box-sizing: border-box; }
    body { margin: 0; padding: 20px; background: var(--bg-1); color: var(--tx-1); font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; font-size: 13px; line-height: 1.45; }
    .wrap { max-width: 820px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px; }
    .header { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding-bottom: 12px; border-bottom: 1px solid var(--bd-1); }
    .header h1 { margin: 0; font-size: 18px; }
    .header p { margin: 2px 0 0; color: var(--tx-2); font-size: 12px; }
    .row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .card { background: var(--bg-2); border: 1px solid var(--bd-1); border-radius: 10px; padding: 14px; display: flex; flex-direction: column; gap: 10px; }
    .card-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
    .card-title { margin: 0; font-size: 14px; font-weight: 600; }
    .badge { display: inline-flex; align-items: center; font-size: 11px; font-weight: 500; padding: 2px 8px; border-radius: 999px; border: 1px solid var(--bd-1); background: var(--bg-3); color: var(--tx-2); }
    .badge.ok { color: var(--ok); } .badge.warn { color: var(--warn); } .badge.err { color: var(--err); } .badge.info { color: var(--info); }
    .profile-item { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 10px 12px; border-radius: 8px; border: 1px solid var(--bd-2); background: var(--bg-1); }
    .profile-item.active { border-color: var(--info); }
    .profile-sub { font-size: 12px; color: var(--tx-2); word-break: break-all; }
    input, textarea, select { width: 100%; padding: 8px 10px; border-radius: 7px; border: 1px solid var(--bd-1); background: var(--bg-1); color: var(--tx-1); font: inherit; }
    textarea { min-height: 76px; resize: vertical; }
    button, a.btn { padding: 7px 12px; border-radius: 7px; border: 1px solid var(--bd-1); background: var(--bg-3); color: var(--tx-1); font: inherit; font-size: 12px; font-weight: 500; cursor: pointer; text-decoration: none; white-space: nowrap; }
    button.primary { background: #0284c7; border-color: #0284c7; color: #fff; }
    button:disabled { opacity: 0.55; cursor: not-allowed; }
    .input-row { display: flex; gap: 8px; } .input-row > input { flex: 1; }
    .grid-3 { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 8px; }
    .notice { display: none; padding: 8px 10px; border-radius: 7px; background: var(--bg-3); border: 1px solid var(--bd-2); font-size: 12px; }
    .notice.show { display: block; } .notice.ok { color: var(--ok); } .notice.err { color: var(--err); }
    .gallery { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
    .thumb { background: repeating-conic-gradient(#1f242d 0% 25%, #2b3240 0% 50%) 50% / 16px 16px; border: 1px solid var(--bd-1); border-radius: 8px; overflow: hidden; }
    .thumb img { width: 100%; display: block; object-fit: contain; max-height: 260px; }
    .thumb-cap { background: var(--bg-1); padding: 6px 8px; font-size: 11px; color: var(--tx-2); word-break: break-all; }
  </style>
</head>
<body>
  <div id="app" class="wrap">Đang tải...</div>
  <script>
    const root = document.getElementById("app");
    let state = null, busy = false, notice = "", noticeKind = "info", files = [];
    const esc = (s) => String(s || "").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;");

    async function api(path, body) {
      const res = await fetch(path, body ? { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body) } : {});
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
      return data;
    }

    function setNotice(msg, kind="info") { notice = msg; noticeKind = kind; render(); }

    async function refresh(silent=false) {
      busy = true; if (!silent) render();
      try {
        state = await api("/api/state");
        if (!silent) setNotice("Đã cập nhật trạng thái mới nhất.", "ok");
      } catch (e) { setNotice(String(e), "err"); }
      finally { busy = false; render(); }
    }

    async function selectProfile(name) {
      busy = true; setNotice("Đang chuyển profile " + name + "...");
      try { state = await api("/api/select-profile", { profile: name }); setNotice("Đã chọn profile " + name, "ok"); }
      catch (e) { setNotice(String(e), "err"); }
      finally { busy = false; render(); }
    }

    async function loginProfile(name) {
      busy = true; setNotice("Đang mở Chrome Google Flow cho profile " + name + "...");
      try {
        const res = await api("/api/login", { profile: name });
        await refresh(true);
        setNotice(res.message || "Đã mở Chrome.", res.ready ? "ok" : "info");
      } catch (e) { setNotice(String(e), "err"); }
      finally { busy = false; render(); }
    }

    async function saveUrl(name, url) {
      busy = true; setNotice("Đang lưu Project URL...");
      try { state = await api("/api/project-url", { profile: name, project_url: url }); setNotice("Đã lưu Project URL cho " + name, "ok"); }
      catch (e) { setNotice(String(e), "err"); }
      finally { busy = false; render(); }
    }

    async function generate(prompt, aspect, bg, variants) {
      if (!prompt.trim()) return setNotice("Vui lòng nhập prompt.", "err");
      busy = true; setNotice("Đang tạo ảnh miễn phí trên Google Flow (15–45s)...");
      try {
        const res = await api("/api/generate", { prompt, aspect_ratio: aspect, background_mode: bg, variants: Number(variants) });
        if (res.ok && res.job && Array.isArray(res.job.files)) {
          files = res.job.files;
          setNotice("Tạo ảnh thành công (" + files.length + " file).", "ok");
        } else {
          setNotice((res.job && res.job.error) || "Tạo ảnh thất bại.", "err");
        }
      } catch (e) { setNotice(String(e), "err"); }
      finally { busy = false; render(); }
    }

    function render() {
      if (!state) { root.innerHTML = "<div class='card'>Đang kết nối...</div>"; return; }
      const active = state.profiles.find(p => p.active) || state.profiles[0];
      const badge = state.session.ready ? '<span class="badge ok">Sẵn sàng tạo ảnh</span>'
        : state.session.needsAction === "WRONG_ACCOUNT_OR_PROJECT_404" ? '<span class="badge err">Lệch tài khoản / 404</span>'
        : state.session.needsAction === "OPEN_PROJECT" ? '<span class="badge warn">Cần mở Project</span>'
        : '<span class="badge">Chưa sẵn sàng</span>';

      root.innerHTML = `
        <div class="header">
          <div>
            <h1>Image Gen Free — Google Flow Studio</h1>
            <p>Web UI cục bộ độc lập · Không cần API key · Quản lý đa Chrome Profile</p>
          </div>
          <div class="row">${badge}<button id="b-ref" ${busy?"disabled":""}>Làm mới</button></div>
        </div>
        <div class="notice ${notice?"show":""} ${noticeKind}">${esc(notice)}</div>
        <div class="card">
          <div class="card-head">
            <h2 class="card-title">1. Quản lý Chrome Profile & Đăng nhập</h2>
            <a class="btn" href="https://flow.google.com/" target="_blank" rel="noreferrer">Mở flow.google.com ↗</a>
          </div>
          ${state.profiles.map(p => `
            <div class="profile-item ${p.active?"active":""}">
              <div>
                <div><strong>${esc(p.name)}</strong> ${p.active?'<span class="badge info">Đang dùng</span>':""} ${p.loggedIn?'<span class="badge ok">Đã đăng nhập</span>':'<span class="badge">Trống</span>'}</div>
                <div class="profile-sub">${esc((p.emails||[]).join(", ") || "Chưa đăng nhập Google")} · CDP :${p.cdpPort}</div>
                ${p.projectUrl ? `<div class="profile-sub">Project: ${esc(p.projectUrl)}</div>` : ""}
              </div>
              <div class="row">
                ${p.active ? "" : `<button data-sel="${esc(p.name)}" ${busy?"disabled":""}>Chọn dùng</button>`}
                <button class="${p.active?"primary":""}" data-log="${esc(p.name)}" ${busy?"disabled":""}>${p.loggedIn?"Mở Chrome":"Đăng nhập"}</button>
              </div>
            </div>
          `).join("")}
          <div class="input-row">
            <input id="in-prof" placeholder="Tên profile mới (vd: personal, work)..." ${busy?"disabled":""} />
            <button id="b-new" class="primary" ${busy?"disabled":""}>+ Tạo & Đăng nhập</button>
          </div>
        </div>
        <div class="card">
          <h2 class="card-title">2. Project URL cho profile "${esc(active.name)}"</h2>
          <div class="input-row">
            <input id="in-url" value="${esc(active.projectUrl || "")}" placeholder="https://flow.google.com/project/..." ${busy?"disabled":""} />
            <button id="b-url" ${busy?"disabled":""}>Lưu URL</button>
          </div>
        </div>
        <div class="card">
          <h2 class="card-title">3. Tạo ảnh nhanh</h2>
          <textarea id="in-prompt" placeholder="Mô tả ảnh cần tạo..." ${busy?"disabled":""}></textarea>
          <div class="grid-3">
            <select id="in-ar" ${busy?"disabled":""}>
              <option value="1:1">Tỉ lệ 1:1</option><option value="16:9">Tỉ lệ 16:9</option><option value="9:16">Tỉ lệ 9:16</option><option value="4:3">Tỉ lệ 4:3</option><option value="3:4">Tỉ lệ 3:4</option>
            </select>
            <select id="in-bg" ${busy?"disabled":""}>
              <option value="none">Nền tự do (theo prompt)</option>
              <option value="transparent">Tách nền trong suốt (PNG alpha)</option>
              <option value="white">Nền trắng phẳng (#FFFFFF)</option>
              <option value="green">Nền xanh lá (#00FF00)</option>
            </select>
            <select id="in-var" ${busy?"disabled":""}>
              <option value="1">1 biến thể</option><option value="2">2 biến thể</option><option value="4">4 biến thể</option>
            </select>
          </div>
          <div class="row"><button id="b-gen" class="primary" ${busy?"disabled":""}>Tạo ảnh miễn phí</button></div>
          ${files.length ? `<div class="gallery">${files.map(f => `<div class="thumb"><img src="/api/file?path=${encodeURIComponent(f)}" alt="" /><div class="thumb-cap">${esc(f)}</div></div>`).join("")}</div>` : ""}
        </div>
      `;
      root.querySelector("#b-ref").onclick = () => refresh();
      root.querySelectorAll("[data-sel]").forEach(b => b.onclick = () => selectProfile(b.dataset.sel));
      root.querySelectorAll("[data-log]").forEach(b => b.onclick = () => loginProfile(b.dataset.log));
      root.querySelector("#b-new").onclick = () => { const n = root.querySelector("#in-prof").value.trim(); if (n) loginProfile(n); };
      root.querySelector("#b-url").onclick = () => saveUrl(active.name, root.querySelector("#in-url").value.trim());
      root.querySelector("#b-gen").onclick = () => generate(root.querySelector("#in-prompt").value, root.querySelector("#in-ar").value, root.querySelector("#in-bg").value, root.querySelector("#in-var").value);
    }

    refresh(true);
  </script>
</body>
</html>
"""


def _state_payload() -> dict[str, Any]:
    active_name, _, _ = resolve_profile()
    session = inspect_flow_auth_status(profile=active_name)
    session["cooldown"] = get_cooldown_status()
    return {
        "ok": True,
        "activeProfile": active_name,
        "profiles": list_profiles(),
        "session": session,
    }


def _make_handler() -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8")
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                body = WEB_UI_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if parsed.path == "/api/state":
                self._send_json(_state_payload())
                return
            if parsed.path == "/api/file":
                qs = urllib.parse.parse_qs(parsed.query)
                raw_path = (qs.get("path") or [""])[0]
                file_path = Path(raw_path).resolve()
                # Chỉ cho phép đọc file ảnh nằm trong thư mục output của plugin để bảo mật.
                try:
                    file_path.relative_to(DEFAULT_OUTPUT_DIR.resolve())
                except ValueError:
                    self._send_json({"error": "Đường dẫn ảnh không nằm trong thư mục output cho phép."}, HTTPStatus.FORBIDDEN)
                    return
                if not file_path.is_file():
                    self._send_json({"error": "Không tìm thấy file ảnh."}, HTTPStatus.NOT_FOUND)
                    return
                mime, _ = mimetypes.guess_type(str(file_path))
                data = file_path.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", mime or "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self._send_json({"error": "Không tìm thấy đường dẫn."}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            try:
                body = self._read_json()
                if parsed.path == "/api/select-profile":
                    set_active_profile(str(body.get("profile") or "default"))
                    self._send_json(_state_payload())
                    return
                if parsed.path == "/api/project-url":
                    set_profile_project_url(
                        str(body.get("profile") or "default"),
                        str(body.get("project_url") or ""),
                    )
                    self._send_json(_state_payload())
                    return
                if parsed.path == "/api/login":
                    res = login_flow(profile=str(body.get("profile") or ""), wait_for_login=False)
                    self._send_json(res)
                    return
                if parsed.path == "/api/generate":
                    job = DEFAULT_JOB_MANAGER.submit(
                        {
                            "prompt": str(body.get("prompt") or ""),
                            "aspect_ratio": str(body.get("aspect_ratio") or "1:1"),
                            "background_mode": str(body.get("background_mode") or "none"),
                            "variants": int(body.get("variants") or 1),
                            "output_dir": str(body.get("output_dir") or DEFAULT_OUTPUT_DIR),
                            "no_text": True,
                        },
                        wait=True,
                    )
                    self._send_json({"ok": job.get("status") != "failed", "job": job})
                    return
                self._send_json({"error": "Endpoint không hỗ trợ."}, HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    return Handler


def run_web_ui(host: str = "127.0.0.1", port: int = 4810, open_browser: bool = True) -> None:
    """Khởi chạy máy chủ Web UI cục bộ cho Image Gen Free."""
    server = ThreadingHTTPServer((host, port), _make_handler())
    url = f"http://{host}:{port}/"
    print(f"Image Gen Free Web UI đang chạy tại: {url}")
    print("Nhấn Ctrl+C để dừng.")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng Image Gen Free Web UI.")
    finally:
        server.server_close()
