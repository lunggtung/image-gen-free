<p align="center">
  <img src="assets/logo.svg" width="88" height="88" alt="Image Gen Free logo" />
</p>

<h1 align="center">Image Gen Free (Google Flow)</h1>

<p align="center">
  <strong>Tạo ảnh miễn phí (0 credits, hỗ trợ tách nền PNG trong suốt) và tạo video an toàn credits qua Google Flow — gói duy nhất dùng được dưới dạng MCP Server, MCP App UI, Antigravity Plugin, CLI và Local Web UI.</strong>
</p>

<p align="center">
  <strong>🇻🇳 Tiếng Việt (Mặc định)</strong> &nbsp;|&nbsp; <a href="README.en.md">🇬🇧 English</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/MCP-FastMCP%20%2B%20MCP%20Apps-0284C7" alt="MCP + MCP Apps" />
  <img src="https://img.shields.io/badge/Browser-Chrome%20CDP-4285F4?logo=googlechrome&logoColor=white" alt="Chrome CDP" />
  <img src="https://img.shields.io/badge/License-MIT-10B981" alt="MIT License" />
</p>

---

## Điểm nổi bật

- **Tạo ảnh hoàn toàn miễn phí (`0 credits`, không cần API key):** Tự động chọn dòng **Nano Banana mới nhất** (hiện tại là `Nano Banana 3`), hỗ trợ đủ **14 tỉ lệ khung hình** (`1:1`, `16:9`, `9:16`, `21:9`, `4:3`, `3:4`, `3:2`, `2:3`, `4:5`, `5:4`, `4:1`, `1:4`, `8:1`, `1:8`), tải bản gốc hoặc upscale **2K miễn phí**.
- **Tách nền trong suốt trực tiếp từ model (`transparent`):** Yêu cầu Google Flow xuất file PNG `RGBA` có kênh alpha thật ngay từ đầu, không cần hậu xử lý cắt nền bằng code.
- **Tạo Video kiểm soát Credits động (chống tiêu oan):** Vì bảng giá credits của Google Flow thay đổi theo thời gian và gói tài khoản, công cụ **đọc trực tiếp số dư `creditsRemaining` và báo giá thật (`dry_run_quote=True`) từ UI Flow**, đồng thời khóa trần cứng `max_credits` trước khi bấm tạo.
- **Quản lý đa Chrome Profile (`Multi-Profile`):** Hỗ trợ tạo và chuyển đổi nhiều tài khoản Google độc lập (`default`, `personal`, `work`...), mỗi profile có cổng CDP và `Project URL` riêng, tự đọc email đang đăng nhập và cảnh báo ngay nếu lệch tài khoản (`WRONG_ACCOUNT_OR_PROJECT_404`).
- **39 kỹ thuật điện ảnh & nhiếp ảnh dựng sẵn:** 14 kỹ thuật Camera, 8 kỹ thuật Sản phẩm/Avatar, 8 kỹ thuật Chuyển cảnh (`first_frame + last_frame`) và 9 kỹ thuật Ảnh nâng cao.
- **Một gói — dùng ở mọi nơi:** Antigravity Plugin (kèm 2 Skills + MCP App Panel), Claude Desktop, Cursor, Windsurf, Claude Code, VS Code, dòng lệnh CLI và Web UI cục bộ độc lập.

---

## Kiến trúc hoạt động

```text
Antigravity / Claude / Cursor / CLI / Web UI
        │  (MCP stdio / MCP Apps / Local HTTP)
        ▼
  image-gen-free (Python FastMCP + Playwright)
        │  (Chrome DevTools Protocol cục bộ)
        ▼
  Google Chrome Profile riêng (~/.image-gen-free/profiles/<tên>)
        │  (Phiên đăng nhập Google của chính bạn)
        ▼
  https://flow.google.com/
```

Công cụ không thu thập mật khẩu và không gửi dữ liệu qua máy chủ trung gian: mọi thao tác chạy trực tiếp trên cửa sổ Chrome cục bộ với phiên đăng nhập của chính bạn.

---

## Yêu cầu hệ thống

| Thành phần | Yêu cầu |
| :--- | :--- |
| **Hệ điều hành** | Windows 10/11, macOS hoặc Linux (cần có màn hình hoạt động để Chrome chạy) |
| **Python** | `3.10` trở lên |
| **Google Chrome** | Đã cài sẵn trên máy (không cần tải Chromium của Playwright) |
| **Tài khoản Google** | Miễn phí trên [flow.google.com](https://flow.google.com/) (Ảnh: `0 credits`; Video: dùng hạn mức credits của tài khoản) |

---

## Cài đặt nhanh

### Cách 1: Cài trực tiếp từ mã nguồn (khuyên dùng)
```bash
git clone https://github.com/lunggtung/image-gen-free.git
cd image-gen-free
pip install -e .
```

### Cách 2: Chạy nhanh bằng `uvx` (không cần clone thủ công)
```bash
uvx --from git+https://github.com/lunggtung/image-gen-free.git image-gen-free-mcp
```

---

## Kết nối & Sử dụng trên từng nền tảng

### 1. Antigravity Plugin (Đầy đủ nhất: MCP + MCP App Panel + 2 Skills)
Copy toàn bộ thư mục repo vào thư mục plugin toàn cục của Antigravity:
- **Windows:** `%USERPROFILE%\.gemini\config\plugins\image-gen-free\`
- **macOS / Linux:** `~/.gemini/config/plugins/image-gen-free/`

Antigravity sẽ tự nhận Plugin, logo, **2 Skills** (`image-gen-free` & `video-gen-flow`) và nút mở **Image Gen Free** ngay trên **Sidebar bên trái** cũng như **Side-pane (`+`)**.

### 2. Claude Desktop / Cursor / Windsurf / Cline / VS Code
Thêm cấu hình sau vào file MCP config của ứng dụng:

```json
{
  "mcpServers": {
    "image-gen-free": {
      "command": "image-gen-free-mcp",
      "env": {
        "PYTHONUTF8": "1"
      }
    }
  }
}
```

- **Claude Code CLI:**
  ```bash
  claude mcp add --scope user image-gen-free -- image-gen-free-mcp
  ```
- Trên các host hỗ trợ **MCP Apps (SEP-1865)** (Antigravity, Claude Desktop, VS Code...), tool `open_image_gen_panel` sẽ hiển thị trực tiếp giao diện nút bấm quản lý profile, xem credits và tạo ảnh/video.

### 3. Dùng độc lập bằng Local Web UI hoặc CLI (không cần IDE)
```bash
# Mở giao diện Web UI cục bộ tại http://127.0.0.1:4810
image-gen-free ui

# Xem danh sách Chrome profile và email đã đăng nhập
image-gen-free profiles

# Mở Chrome đăng nhập 1 lần (hoặc tạo profile mới tên 'work')
image-gen-free login --profile work

# Kiểm tra số dư credits thực tế của tài khoản
image-gen-free credits

# Tạo ảnh miễn phí (tự tách nền PNG trong suốt)
image-gen-free gen "2D fantasy RPG health potion bottle, crisp ink outline" --aspect 1:1 --bg transparent --out ./outputs

# Xem báo giá credits thật cho Video (KHÔNG trừ credit)
image-gen-free video "Slow cinematic push-in on a glowing potion bottle" --model Omni --resolution 720p --aspect 16:9 --quote

# Tạo Video có khóa trần max_credits
image-gen-free video "Slow cinematic push-in on a glowing potion bottle" --model Omni --resolution 720p --max-credits 25 --out ./outputs

# Xem 39 kỹ thuật điện ảnh & nhiếp ảnh dựng sẵn
image-gen-free techniques
```

---

## Danh sách 16 MCP Tools

| Nhóm | Tool | Chức năng |
| :--- | :--- | :--- |
| **MCP App UI** | `open_image_gen_panel` | Mở giao diện tương tác quản lý Profile, Credits và Tạo ảnh/video |
| **Quản lý phiên** | `flow_configure` | AI Agent tự cấu hình trọn gói: đổi profile, lưu Project URL, bật/tắt ẩn Chrome, Low-RAM, Auto-Close và đóng Chrome |
| | `flow_image_profile_list` | Liệt kê mọi Chrome profile kèm email Google, cổng CDP, Project URL |
| | `flow_image_session_status` | Kiểm tra trạng thái CDP, đăng nhập, Project và cooldown |
| | `flow_image_login` | Chọn profile có sẵn hoặc tạo profile mới rồi mở Chrome đăng nhập 1 chạm |
| | `flow_export_session` / `flow_import_session` | Xuất/nạp file `session.json` (cookie Playwright) giúp AI Agent trên VPS tự nạp phiên mà không cần VNC |
| | `flow_account_credits` | Đọc số dư credits thực tế và gói tài khoản trực tiếp từ UI Flow |
| **Tạo Ảnh (0 cr)** | `flow_image_generate` | Tạo ảnh 0 credits (`aspect_ratio`, `background_mode="transparent"`, `model="latest"`, `technique`, `reference_images`, `download_quality="2k"`) |
| **Tạo Video** | `flow_video_generate` | Tạo video (`Frames`: `first_frame`/`last_frame`, `Ingredients`: `reference_images`, `model`, `resolution`, `dry_run_quote`, `max_credits`) |
| **Kỹ thuật & Kho** | `flow_techniques_list` | Tra cứu 39 preset kỹ thuật (`camera`, `product`, `transition`, `image`) |
| | `flow_project_assets` | Liệt kê ảnh/video đang có trong Project để tái sử dụng qua `asset:<tên>` |
| | `flow_download_asset` | Tải lại miễn phí ảnh/video trong Project (bản gốc hoặc upscale `2k`/`1080p`) |
| **Character & Job** | `flow_image_character_upsert` / `list` | Lưu và tái sử dụng hồ sơ khóa nhân vật/phong cách (`Character Lock`) |
| | `flow_image_job_status` | Theo dõi tiến độ job nền (đặc biệt khi render video) |

*(Ngoài ra có 3 app-only tools `app_get_panel_state`, `app_select_profile`, `app_save_profile_project_url` phục vụ nội bộ MCP App UI.)*

---

## Bộ 2 Skills đi kèm cho AI Agent

1. **[skills/image-gen-free/SKILL.md](skills/image-gen-free/SKILL.md):** Quy trình 5 bước tạo/sửa ảnh 0 credits nâng cao (chọn model mới nhất, tách nền `transparent`, 9 preset ảnh `img-*`, `Exact Reference-Lock`, tái sử dụng `asset:<tên>`, bắt buộc tự soi ảnh trước khi bàn giao).
2. **[skills/video-gen-flow/SKILL.md](skills/video-gen-flow/SKILL.md):** Quy trình sản xuất video an toàn credits (luôn đọc số dư + `dry_run_quote` xác nhận trước khi tiêu credits, kỷ luật **Keyframe-First**, timeline từng giây cho thoại/hành động, 30 kỹ thuật điện ảnh và danh sách lỗi model video cần tránh).

---

## Biến môi trường tùy chọn

| Biến môi trường | Mặc định | Mô tả |
| :--- | :--- | :--- |
| `IMAGE_GEN_FREE_HOME` | `~/.image-gen-free` | Thư mục lưu profiles, config, downloads và outputs |
| `IMAGE_GEN_FREE_CDP_PORT` | `9333` | Cổng Chrome CDP mặc định cho profile `default` |
| `IMAGE_GEN_FREE_CHROME` | *(tự dò)* | Đường dẫn tùy chỉnh tới file thực thi Google Chrome |
| `IMAGE_GEN_FREE_PROFILE` | *(active)* | Ghi đè tên profile mặc định |
| `FLOW_PROJECT_URL` | *(theo profile)* | URL Project Google Flow mặc định nếu profile chưa lưu riêng |
| `IMAGE_GEN_FREE_LOW_RAM` | `0` | Đặt `1` trên VPS RAM nhỏ (`1–2 GiB`) để bật bộ cờ tiết kiệm RAM cho Chrome (`--disable-gpu`, `--disable-extensions`, `--renderer-process-limit=2`...) |
| `IMAGE_GEN_FREE_AUTO_CLOSE` | `0` | Đặt `1` để tự động đóng sạch Chrome (`Browser.close`) ngay sau khi tạo ảnh/video xong, trả lại ~500 MB RAM cho VPS |
| `IMAGE_GEN_FREE_HIDE_WINDOW` | `0` | Đặt `1` (hoặc bấm nút **Ẩn Chrome** trên Panel) để mở Chrome chạy ngầm ngoài màn hình không cướp focus khi tạo ảnh/video; vẫn tự hiện cửa sổ khi gọi `login` |
| `IMAGE_GEN_FREE_NO_SANDBOX` | *(tự bật nếu root)* | Đặt `1` để thêm `--no-sandbox` khi chạy trong Docker/container Linux |

---

## Chạy trên VPS Linux RAM nhỏ (AWS `t3.micro` 1 GiB RAM + Hermes Agent / OpenClaw)

Google Flow không chạy ổn định ở chế độ `--headless` thuần (do reCAPTCHA ngầm và bước đăng nhập Google), nhưng bạn vẫn chạy được trên VPS Ubuntu/Debian `1 GiB RAM` bằng màn hình ảo `Xvfb` + Swap + chế độ tiết kiệm RAM:

```bash
# 1. Tạo Swap 4 GB (bắt buộc với VPS 1 GiB RAM)
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile

# 2. Cài Xvfb, x11vnc và Google Chrome
sudo apt update && sudo apt install -y xvfb x11vnc wget gnupg python3-pip
wget -qO- https://dl.google.com/linux/linux_signing_key.pub | sudo gpg --dearmor -o /usr/share/keyrings/google-chrome.gpg
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/google-chrome.gpg] http://dl.google.com/linux/chrome/deb/ stable main" | sudo tee /etc/apt/sources.list.d/google-chrome.list
sudo apt update && sudo apt install -y google-chrome-stable
pip install git+https://github.com/lunggtung/image-gen-free.git

# 3. Chạy màn hình ảo 16-bit (nhẹ RAM, không cần window manager)
Xvfb :99 -screen 0 1280x800x16 -ac &

# 4. Nạp phiên không cần VNC (xuất từ máy nhà bằng `image-gen-free export-session --out session.json`, scp lên VPS rồi chạy):
DISPLAY=:99 IMAGE_GEN_FREE_LOW_RAM=1 image-gen-free import-session ~/session.json --profile default && rm -f ~/session.json

# (Hoặc đăng nhập trực tiếp 1 lần qua SSH Tunnel + VNC nếu Google yêu cầu xác minh trên IP mới:)
# DISPLAY=:99 IMAGE_GEN_FREE_LOW_RAM=1 image-gen-free login --profile default
# x11vnc -display :99 -localhost -nopw -rfbport 5900 -once
```

Sau khi đăng nhập 1 lần xong, cấu hình MCP cho Hermes Agent / OpenClaw trên VPS:
```json
{
  "mcpServers": {
    "image-gen-free": {
      "command": "image-gen-free-mcp",
      "env": {
        "DISPLAY": ":99",
        "IMAGE_GEN_FREE_LOW_RAM": "1",
        "IMAGE_GEN_FREE_AUTO_CLOSE": "1",
        "PYTHONUTF8": "1"
      }
    }
  }
}
```
Hoặc đóng Chrome thủ công bất cứ lúc nào để giải phóng RAM: `image-gen-free close`.

---

## Xử lý lỗi thường gặp

| Mã lỗi / Tình huống | Cách xử lý |
| :--- | :--- |
| `AUTH_REQUIRED` | Gọi `flow_image_login()` (hoặc bấm **Đăng nhập** trên Panel), đăng nhập Google 1 lần trên cửa sổ Chrome vừa mở. |
| `WRONG_ACCOUNT_OR_PROJECT_404` | Email đang đăng nhập ở profile hiện tại không phải chủ sở hữu Project URL. Hãy chuyển sang profile đúng tài khoản hoặc tạo profile mới. |
| `CREDIT_LIMIT_EXCEEDED` | Báo giá thực tế của Flow cao hơn `max_credits`. Đã tự hủy trước khi bấm tạo (`0 credits` bị trừ); hãy tăng `max_credits` hoặc giảm `resolution` xuống `360p`. |
| `POLICY_REFUSAL` | Google Flow từ chối do chính sách (ví dụ dùng ảnh chụp người thật cho video). Đổi sang nhân vật vẽ từ mô tả hoặc chỉnh lại prompt. |
| `Cooldown active` | Flow vừa giới hạn tốc độ tạm thời; chờ hết bộ đếm `remainingSeconds` trước khi tiếp tục. |

---

## Phát triển & Build lại MCP App UI

Nếu bạn chỉnh sửa giao diện tại `ui/src/panel.ts`:

```bash
cd ui
pnpm install
node build.mjs
# Copy file HTML đơn tự chứa vào package data:
# Windows: copy /Y dist\panel.html ..\src\image_gen_free\assets\panel.html
# macOS/Linux: cp dist/panel.html ../src/image_gen_free/assets/panel.html
```

---

## Giấy phép

Phát hành theo giấy phép [MIT](LICENSE). Vui lòng tuân thủ điều khoản sử dụng của Google Flow khi vận hành.
