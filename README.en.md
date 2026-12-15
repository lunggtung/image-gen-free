<p align="center">
  <img src="assets/logo.svg" width="88" height="88" alt="Image Gen Free logo" />
</p>

<h1 align="center">Image Gen Free (Google Flow)</h1>

<p align="center">
  <strong>Free image generation (0 credits, native transparent PNG alpha support) and credit-safe video generation powered by Google Flow — one package that runs as an MCP Server, MCP App UI, Antigravity Plugin, CLI, and standalone Local Web UI.</strong>
</p>

<p align="center">
  <a href="README.md">🇻🇳 Tiếng Việt (Mặc định)</a> &nbsp;|&nbsp; <strong>🇬🇧 English</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/MCP-FastMCP%20%2B%20MCP%20Apps-0284C7" alt="MCP + MCP Apps" />
  <img src="https://img.shields.io/badge/Browser-Chrome%20CDP-4285F4?logo=googlechrome&logoColor=white" alt="Chrome CDP" />
  <img src="https://img.shields.io/badge/License-MIT-10B981" alt="MIT License" />
</p>

---

## Highlights

- **Free Image Generation (`0 credits`, no API key):** Automatically picks the newest **Nano Banana** model (`Nano Banana 3` today), supports all **14 Flow image aspect ratios** (`1:1`, `16:9`, `9:16`, `21:9`, `4:3`, `3:4`, `3:2`, `2:3`, `4:5`, `5:4`, `4:1`, `1:4`, `8:1`, `1:8`), plus free original and **2K upscale** downloads.
- **Native Transparent PNG Cutouts (`transparent`):** Requests isolated subjects on a real `RGBA` transparent alpha channel directly from Google Flow — no local chroma-key code required.
- **Credit-Safe Video Generation (Live Quotes & Hard Caps):** Because Google Flow credit pricing changes over time and across plans, the server **reads your live credit balance (`creditsRemaining`) and live credit quote (`dry_run_quote=True`) directly from Flow's UI**, enforcing a hard `max_credits` ceiling before clicking Generate.
- **Multi-Profile Chrome Management:** Create and switch between isolated Google accounts (`default`, `personal`, `work`...), each with its own CDP port and saved `Project URL`, automatic signed-in email detection, and explicit `WRONG_ACCOUNT_OR_PROJECT_404` protection.
- **39 Built-in Cinematic & Photo Techniques:** 14 Camera moves, 8 Product/Avatar shots, 8 Frame-to-Frame transitions (`first_frame + last_frame`), and 9 Advanced Image presets.
- **One Package, Everywhere:** Antigravity Plugin (bundled with 2 Skills + MCP App Panel), Claude Desktop, Cursor, Windsurf, Claude Code, VS Code, CLI, and a zero-dependency Local Web UI.

---

## Architecture

```text
Antigravity / Claude / Cursor / CLI / Web UI
        │  (MCP stdio / MCP Apps / Local HTTP)
        ▼
  image-gen-free (Python FastMCP + Playwright)
        │  (Local Chrome DevTools Protocol)
        ▼
  Dedicated Chrome Profile (~/.image-gen-free/profiles/<name>)
        │  (Your own signed-in Google session)
        ▼
  https://flow.google.com/
```

No passwords are ever collected and no third-party proxy is involved: everything runs locally through your own signed-in Chrome profile.

---

## Requirements

| Component | Requirement |
| :--- | :--- |
| **OS** | Windows 10/11, macOS, or Linux (active display required while Chrome runs) |
| **Python** | `3.10+` |
| **Google Chrome** | Installed locally (no need to download Playwright's Chromium binary) |
| **Google Account** | Free at [flow.google.com](https://flow.google.com/) (Stills: `0 credits`; Videos: uses your account's Flow credits) |

---

## Quick Install

### Option 1: Install from source (recommended)
```bash
git clone https://github.com/lunggtung/image-gen-free.git
cd image-gen-free
pip install -e .
```

### Option 2: Run directly with `uvx`
```bash
uvx --from git+https://github.com/lunggtung/image-gen-free.git image-gen-free-mcp
```

---

## Platform Setup

### 1. Antigravity Plugin (Full Bundle: MCP + MCP App Panel + 2 Skills)
Copy this repository folder into Antigravity's global plugins directory:
- **Windows:** `%USERPROFILE%\.gemini\config\plugins\image-gen-free\`
- **macOS / Linux:** `~/.gemini/config/plugins/image-gen-free/`

Antigravity automatically discovers the plugin, logo, **2 Skills** (`image-gen-free` & `video-gen-flow`), and the **Image Gen Free** panel in both the **left sidebar** and the **side pane (`+`)**.

### 2. Claude Desktop / Cursor / Windsurf / Cline / VS Code
Add this entry to your MCP client configuration:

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
- On MCP hosts supporting **MCP Apps (SEP-1865)** (Antigravity, Claude Desktop, VS Code...), `open_image_gen_panel` renders the interactive control panel directly inside the app.

### 3. Standalone Local Web UI & CLI (No IDE Needed)
```bash
# Launch the standalone Local Web UI at http://127.0.0.1:4810
image-gen-free ui

# List Chrome profiles and signed-in Google emails
image-gen-free profiles

# Sign in once (or create a brand-new profile named 'work')
image-gen-free login --profile work

# Read live Flow credit balance
image-gen-free credits

# Generate a free image with native transparent PNG alpha
image-gen-free gen "2D fantasy RPG health potion bottle, crisp ink outline" --aspect 1:1 --bg transparent --out ./outputs

# Check live Flow video credit quote WITHOUT spending any credits
image-gen-free video "Slow cinematic push-in on a glowing potion bottle" --model Omni --resolution 720p --aspect 16:9 --quote

# Generate a video guarded by max_credits
image-gen-free video "Slow cinematic push-in on a glowing potion bottle" --model Omni --resolution 720p --max-credits 25 --out ./outputs

# Browse all 39 built-in camera/product/transition/image techniques
image-gen-free techniques
```

---

## MCP Tools Reference (16 Tools)

| Category | Tool | Purpose |
| :--- | :--- | :--- |
| **MCP App UI** | `open_image_gen_panel` | Opens the interactive panel for profiles, live credits, and quick image/video generation |
| **Session & Profiles** | `flow_configure` | Full agent self-configuration: switch profile, save Project URL, toggle hidden Chrome, Low-RAM, Auto-Close, and close Chrome |
| | `flow_image_profile_list` | Lists Chrome profiles with signed-in emails, CDP ports, and saved Project URLs |
| | `flow_image_session_status` | Checks CDP, sign-in state, open Project, and cooldown |
| | `flow_image_login` | Selects an existing profile or creates a new one and opens Chrome for one-time sign-in |
| | `flow_export_session` / `flow_import_session` | Exports/imports Playwright cookie `session.json` so a VPS agent can load a session without VNC |
| | `flow_account_credits` | Reads live `creditsRemaining` and plan directly from Flow's UI |
| **Free Images (0 cr)** | `flow_image_generate` | Generates 0-credit images (`aspect_ratio`, `background_mode="transparent"`, `model="latest"`, `technique`, `reference_images`, `download_quality="2k"`) |
| **Credit-Safe Video** | `flow_video_generate` | Generates videos (`Frames`: `first_frame`/`last_frame`, `Ingredients`: `reference_images`, `model`, `resolution`, `dry_run_quote`, `max_credits`) |
| **Techniques & Library** | `flow_techniques_list` | Lists 39 curated presets (`camera`, `product`, `transition`, `image`) |
| | `flow_project_assets` | Lists existing Flow project tiles reusable via `asset:<name>` |
| | `flow_download_asset` | Re-downloads existing project media for free (original or `2k`/`1080p` upscale) |
| **Characters & Jobs** | `flow_image_character_upsert` / `list` | Saves and reuses `Character Lock` profiles across shots |
| | `flow_image_job_status` | Polls async background jobs (recommended for video renders) |

*(Plus 3 internal app-only tools: `app_get_panel_state`, `app_select_profile`, `app_save_profile_project_url`.)*

---

## Bundled Agent Skills

1. **[skills/image-gen-free/SKILL.md](skills/image-gen-free/SKILL.md):** 5-step workflow for advanced 0-credit still generation (latest Nano Banana selection, native `transparent` PNG alpha, 9 image presets, `Exact Reference-Lock`, `asset:<name>` reuse, mandatory visual inspection before handoff).
2. **[skills/video-gen-flow/SKILL.md](skills/video-gen-flow/SKILL.md):** Credit-safe video production playbook (live balance + `dry_run_quote` confirmation before spending, **Keyframe-First** discipline, second-by-second dialogue/action timelines, 30 film techniques, and known video-model pitfalls to avoid).

---

## Optional Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `IMAGE_GEN_FREE_HOME` | `~/.image-gen-free` | Directory for profiles, config, downloads, and outputs |
| `IMAGE_GEN_FREE_CDP_PORT` | `9333` | Default Chrome CDP port for the `default` profile |
| `IMAGE_GEN_FREE_CHROME` | *(auto-detected)* | Custom path to the Google Chrome executable |
| `IMAGE_GEN_FREE_PROFILE` | *(active)* | Override the active Chrome profile name |
| `FLOW_PROJECT_URL` | *(per profile)* | Fallback Google Flow Project URL if none is saved on the profile |
| `IMAGE_GEN_FREE_LOW_RAM` | `0` | Set to `1` on small-RAM VPS (`1–2 GiB`) to enable low-memory Chrome flags (`--disable-gpu`, `--disable-extensions`, `--renderer-process-limit=2`, etc.) |
| `IMAGE_GEN_FREE_AUTO_CLOSE` | `0` | Set to `1` to gracefully close Chrome (`Browser.close`) right after each generation completes, freeing ~500 MB RAM on a VPS |
| `IMAGE_GEN_FREE_HIDE_WINDOW` | `0` | Set to `1` (or toggle **Ẩn Chrome** in the Panel) to launch Chrome off-screen without stealing focus during generation; automatically restores visibility on `login` |
| `IMAGE_GEN_FREE_NO_SANDBOX` | *(auto if root)* | Set to `1` to append `--no-sandbox` inside Linux containers/Docker |

---

## Running on a Small Linux VPS (e.g. AWS `t3.micro` 1 GiB RAM + Hermes Agent / OpenClaw)

Google Flow does not work reliably in pure `--headless` mode (invisible reCAPTCHA and initial Google sign-in), but it runs cleanly on a 1 GiB Ubuntu/Debian VPS using a virtual display (`Xvfb`), swap, and on-demand Low-RAM flags:

```bash
# 1. Add 4 GB swap (essential on 1 GiB RAM VPS)
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile

# 2. Install Xvfb, x11vnc, and Google Chrome
sudo apt update && sudo apt install -y xvfb x11vnc wget gnupg python3-pip
wget -qO- https://dl.google.com/linux/linux_signing_key.pub | sudo gpg --dearmor -o /usr/share/keyrings/google-chrome.gpg
echo "deb [arch=amd64 signed-by=/usr/share/keyrings/google-chrome.gpg] http://dl.google.com/linux/chrome/deb/ stable main" | sudo tee /etc/apt/sources.list.d/google-chrome.list
sudo apt update && sudo apt install -y google-chrome-stable
pip install git+https://github.com/lunggtung/image-gen-free.git

# 3. Start a lightweight 16-bit virtual display (no window manager needed)
Xvfb :99 -screen 0 1280x800x16 -ac &

# 4. Load a session with zero VNC (export on your local PC via `image-gen-free export-session --out session.json`, scp to VPS, then run):
DISPLAY=:99 IMAGE_GEN_FREE_LOW_RAM=1 image-gen-free import-session ~/session.json --profile default && rm -f ~/session.json

# (Or sign in directly once over an SSH tunnel + VNC if Google asks to verify the new IP:)
# DISPLAY=:99 IMAGE_GEN_FREE_LOW_RAM=1 image-gen-free login --profile default
# x11vnc -display :99 -localhost -nopw -rfbport 5900 -once
```

Then configure your VPS agent (Hermes Agent / OpenClaw) MCP entry with on-demand auto-close:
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
You can also close Chrome manually at any time to reclaim RAM: `image-gen-free close`.

---

## Troubleshooting

| Error / State | Resolution |
| :--- | :--- |
| `AUTH_REQUIRED` | Call `flow_image_login()` (or click **Đăng nhập / Sign in** on the Panel) and sign into Google once in the opened Chrome window. |
| `WRONG_ACCOUNT_OR_PROJECT_404` | The active profile's Google email does not own the configured Project URL. Switch to the matching profile or create a new one. |
| `CREDIT_LIMIT_EXCEEDED` | Flow's live credit quote exceeded `max_credits`. Aborted before clicking Generate (`0 credits` spent); raise `max_credits` or lower `resolution` to `360p`. |
| `POLICY_REFUSAL` | Flow declined the generation for policy reasons (e.g., uploading a real-looking person photo for video). Draw the character from description or adjust the prompt. |
| `Cooldown active` | Temporary rate-limit cooldown is active; wait for `remainingSeconds` to expire. |

---

## Rebuilding the MCP App UI

When editing `ui/src/panel.ts`:

```bash
cd ui
pnpm install
node build.mjs
# Copy the single-file bundle into package data:
# Windows: copy /Y dist\panel.html ..\src\image_gen_free\assets\panel.html
# macOS/Linux: cp dist/panel.html ../src/image_gen_free/assets/panel.html
```

---

## License

Released under the [MIT License](LICENSE). Please follow Google Flow's Terms of Service when using this tool.
