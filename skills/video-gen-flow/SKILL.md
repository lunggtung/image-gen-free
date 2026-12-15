---
name: video-gen-flow
description: Generate AI videos on Google Flow (Omni 1.1 Flash, Veo 3.1 Lite/Fast/Quality) with live credit balance checks, live credit quotes, hard max_credits caps, first/last frame transitions, ingredient references, and 30+ cinematic camera/product/transition techniques. Use whenever the user asks to generate videos with Google Flow, animate an image, create frame-to-frame transitions, or check Flow video credit costs.
---

# Video Gen Flow (Google Flow — Credit-Safe Video Production)

Generate videos on Google Flow (`https://flow.google.com/`) through the `image-gen-free` MCP server. Unlike stills (0 credits), **video generation spends Google Flow credits, and credit pricing changes over time** — always read live quotes directly from Flow and confirm with the user before spending.

## Golden Credit Rules (Non-Negotiable)

1. **Never assume or hardcode credit prices.** Always check live balance with `flow_account_credits()` and live cost with `flow_video_generate(..., dry_run_quote=True)` before spending.
2. **Always confirm with the user before spending credits.** Report:
   - Current balance (`creditsRemaining` & `plan`),
   - Live quoted cost (`quotedCredits`) for the chosen model/duration/resolution/variants,
   - The `max_credits` hard cap that will guard the run.
   Wait for the user's go-ahead before calling `flow_video_generate(..., dry_run_quote=False)`.
3. **Keyframe-First Discipline (0 credits before paid video):**
   - Generate and approve still keyframes for **free** using `flow_image_generate` first.
   - Only spend video credits once composition, character appearance, and lighting are approved.
4. **Always run video jobs asynchronously (`wait=False`)** and poll with `flow_image_job_status(job_id)` so long renders (1–5 minutes) never hit MCP client timeouts.

## Choosing Flow Video Modes & Models

### Two Composer Modes (Mutually Exclusive in Direct Composer)
- **`Frames` mode (`first_frame` and/or `last_frame`):**
  - `first_frame` only: Image-to-Video (animate an approved keyframe).
  - `first_frame` + `last_frame`: controlled transition between two free keyframes (morph, whip pan, before/after, logo resolve).
  - `first_frame == last_frame`: seamless loop or 360° turntable spin.
- **`Ingredients` mode (`reference_images`, up to 3):**
  - Keep a character, product, or location consistent across shots without locking frame 0.
  - Reuse existing Flow project tiles via `"asset:<exact_name>"` (list with `flow_project_assets()`).

### Model Families (Always Verify Live Quote via `dry_run_quote=True`)
Google Flow updates model versions and options by account tier (Free vs Pro/Ultra), so **never hardcode exact version numbers or prices**:
- **`Omni`** (default — matches newest Omni Flash on Flow, e.g. `Omni 1.2 Flash`): supports `360p`/`720p`, `16:9`/`9:16`, lowest credit cost, best for drafts, game animations, and `first_frame + last_frame` transitions.
- **`Veo 3.1 - Lite`:** available on Free and paid plans.
- **`Veo 3.1 - Fast` / `Veo 3.1 - Quality`:** higher-tier cinematic models (available on paid Google AI plans; require raising `max_credits` explicitly after user approval).

## Standard 5-Step Video Workflow

### Step 1: Session, Configuration & Live Credit Check
1. Use `flow_configure(...)` whenever you need to switch profiles, save a profile's Project URL, toggle hidden Chrome (`hide_chrome=True`), enable VPS Low-RAM / Auto-Close (`low_ram=True, auto_close=True`), or close Chrome after a run (`close_chrome=True`).
2. Call `flow_image_session_status()` (ensure `ready == true`).
3. Call `flow_account_credits()` to read the real `creditsRemaining` and `plan`.

### Step 2: Prepare Free Keyframes (Recommended)
- If starting from scratch, generate the start/end still(s) with `flow_image_generate` (0 credits) and inspect them via `read_file` until approved.
- For characters that will appear in video, draw the character from a text description rather than uploading a real person's photo (real photos often trigger Flow's "prominent real person" video policy refusal).

### Step 3: Craft a Video-Grade Prompt & Pick 1 Technique
Follow the 6-part prompt order (English, single continuous shot):
`[Subject & One Clear Action] -> [Shot Size & Camera Move] -> [Location] -> [Visual Style] -> [Lighting] -> [Sound / Dialogue]`

- Call `flow_techniques_list(category="camera" | "product" | "transition")` and pass **at most one** `technique` ID per clip (two camera moves fight each other).
- **Second-by-second timeline for dialogue + action:** Always place spoken lines *inside* the timeline at the exact second (`"0.0-1.5s: she says 'Watch this.' with hands still; 1.5-3.2s: only after speaking, she taps the lamp"`). Never put dialogue in a separate block.
- **Describe visible proof for spoken references:** If a character says `"Downhill!"`, describe the visible steep slope from the camera's perspective at the same second.
- **Avoid what video models break:**
  - Never flip a bottle/phone/product end-over-end (the lid/cap jumps to the wrong side). Keep orientation fixed.
  - Avoid clear straws when drinking (liquid does not rise); use opaque straws or drink from the rim.
  - Avoid negative object naming (`"never holding a phone"` spawns a second phone); describe camera placement instead.
  - Avoid mid-clip time-stamped location changes (`"at 6s enters a square"` causes a hard jump cut); introduce the new space naturally from second 0 or split into two clips.
  - Avoid complex chaotic micro-physics (confetti, shattering crates, crowds reacting, objects tossed between hands, turning vehicles in tracking shots).
  - For UGC product ads: keep the person holding the product steady near the lens while talking; show demos as a separate hands-free cutaway shot.

### Step 4: Live Quote -> Confirm -> Generate
1. Call `flow_video_generate(..., dry_run_quote=True, max_credits=...)` to read the real `quotedCredits` from Flow.
2. Present the quote and remaining balance to the user and get confirmation.
3. Call `flow_video_generate(..., dry_run_quote=False, max_credits=quotedCredits, wait=False)` and poll `flow_image_job_status(job_id)` until `completed` or `failed`.

### Step 5: Frame-by-Frame Inspection & Handoff
- Do not judge a clip by frame 0 and the last frame alone — morph artifacts happen mid-motion. Inspect sampled frames (or play/check the clip) before presenting it.
- If Flow fails with a transient server error, `flow_bridge` automatically retries once for free using Flow's Retry button. If it returns `POLICY_REFUSAL`, relay Flow's exact message and adjust the prompt/input before retrying.
- Return clickable links (`file:///...`) and report the actual `quotedCredits` used.
