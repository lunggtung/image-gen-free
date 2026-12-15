---
name: image-gen-free
description: Generate and edit free images (0 credits) using Google Flow via the image-gen-free MCP server over local Chrome CDP. Use whenever the user asks to generate images for free, create transparent PNG assets, edit/restyle photos with references, use Flow image presets, keep character/product consistency, or prepare free keyframes before video generation.
---

# Image Gen Free (Google Flow — Advanced Free Stills)

Generate and iterate high-resolution images for **0 credits** on Google Flow (`https://flow.google.com/`) using the `image-gen-free` MCP server over local Chrome CDP — no API key required.

## Core Rules

1. **Always check session & profile state first** — verify Chrome CDP, signed-in email, and open Project before generating.
2. **Never spam during cooldown** — if `cooldown.active` is `true`, report `remainingSeconds` and stop.
3. **Write affirmative English prompts** — describe what MUST appear; never name unwanted objects in negative phrasing (e.g. avoid "no phone", "without hat") because image models frequently render negated nouns.
4. **Exact Reference-Lock & Reuse Project Assets:**
   - Pass exact absolute local file paths in `reference_images` (up to 3) — the MCP uploads each file under a unique name and attaches it through Flow's Asset Picker.
   - To reuse an image already in the Flow project without re-uploading, call `flow_project_assets()` and pass `"asset:<exact_name>"` in `reference_images`.
5. **Default to the latest image model (`model="latest"`)** — picks the newest non-Lite Nano Banana automatically (0 credits). `Nano Banana Pro` and `Nano Banana 2 Lite` are also 0 credits when explicitly requested.
6. **Inspect before handoff** — always open generated image(s) with `read_file` before reporting completion.

## Standard 5-Step Workflow

### Step 1: Pre-Flight Session, Profile & Self-Configuration
1. **Self-configure anything the user asks via `flow_configure(...)`** without making the user click the UI:
   - Switch active profile: `flow_configure(active_profile="work")`
   - Save/update a profile's Project URL: `flow_configure(profile="work", project_url="https://flow.google.com/project/...")`
   - Enable/disable hidden off-screen Chrome: `flow_configure(hide_chrome=True)`
   - Enable/disable VPS Low-RAM or Auto-Close: `flow_configure(low_ram=True, auto_close=True)`
   - Close Chrome immediately to free RAM: `flow_configure(close_chrome=True)`
   - Transfer a signed-in session to a VPS without VNC: call `flow_export_session(output_path=...)` on a signed-in machine and `flow_import_session(session_path=...)` on the VPS. **Never read or paste raw cookie JSON into chat**; delete temporary session files after importing.
2. Call `flow_image_profile_list()` when checking available accounts/emails.
3. Call `flow_image_session_status(profile=...)` (omit `profile` for active profile).
4. Handle state:
   - `cooldown.active == true` -> report `remainingSeconds` and stop.
   - `needsAction == "WRONG_ACCOUNT_OR_PROJECT_404"` -> show the active profile/email, list profiles via `flow_image_profile_list()`, and ask whether to switch or create a new profile with `flow_image_login(profile="<name>")`.
   - `ready == false` (`LAUNCH_CHROME`, `SIGN_IN`, `OPEN_PROJECT`) -> call `flow_image_login(profile=..., wait_for_login=False)` and wait for user confirmation.

### Step 2: Compose Prompt & Choose Advanced Image Options
Structure single-paragraph English prompts:
`[Subject & Action] + [Art Style / Medium] + [Composition & Lens/Angle] + [Lighting & Palette] + [Background]`

Choose parameters deliberately:
- `aspect_ratio`: `"1:1"` (icons/logos/game items), `"16:9"` (banners/cinematic frames), `"9:16"` (mobile/vertical), `"4:3"` or `"3:4"`.
- `variants`: `1` (fast iteration) to `4` (exploring options).
- `background_mode`:
  - `"none"` (default) for full scenes and illustrations.
  - `"transparent"` to ask Google Flow directly for an isolated subject on a real transparent PNG alpha background (no code cutout required).
  - `"white"`, `"green"`, or `"magenta"` for flat solid/chroma backdrops.
- `technique`: optionally pass one of the **9 built-in image presets** (discover via `flow_techniques_list(category="image")`):
  - `img-hero-shot`, `img-white-bg`, `img-cleanup`, `img-restore`, `img-figurine`, `img-outfit`, `img-flat-lay`, `img-cinematic`, `img-insert-person`.
- `download_quality`: `"original"` (default) or `"2k"` for free 2K upscale download.
- `no_text`: `True` (default); set `False` only when explicit typography/title text is requested inside the image.

### Step 3: Character & Series Consistency
- **Single edit / style match:** pass `reference_images=["C:/abs/path/ref.png"]` or `["asset:<name>"]`.
- **Multi-scene character/product series:**
  1. Call `flow_image_character_upsert(character_id, name, description, reference_images=[...])`.
  2. Pass `character_id` to every `flow_image_generate` call.
  3. **Important for video-bound characters:** generate character portraits from a text description rather than a photo of a real person (real-looking photos work for stills, but Flow may block videos with a "prominent real person" policy error).

### Step 4: Generate & Re-Download Free
- Call `flow_image_generate(..., wait=True)` (typically 15–45s).
- To re-download or upscale an existing project tile for free without regenerating, call `flow_download_asset(asset_name, download_quality="2k")`.

### Step 5: Visual QA & Handoff
1. Inspect every output file in `job.files` using `read_file`.
2. Verify: subject accuracy, aspect ratio, clean edges/alpha (if `transparent`), no garbled text/artifacts, and faithful preservation of fixed traits when references were used.
3. Refine and retry at most twice if clearly off-spec, then present clickable file links (`file:///...`).

## Troubleshooting

| Error / State | Action |
| :--- | :--- |
| `AUTH_REQUIRED` / `SIGN_IN` | Call `flow_image_login()` and ask the user to sign in once in Chrome. |
| `WRONG_ACCOUNT_OR_PROJECT_404` | Active profile email does not own the configured Project URL. Switch or create a profile via `flow_image_login(profile="...")`. |
| `POLICY_REFUSAL` | Relay Flow's exact policy message to the user; do not retry the same prompt/photo unchanged. |
| `cooldown.active == true` | Stop and report `remainingSeconds`. |
