import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";

interface ProfileRecord {
  name: string;
  path: string;
  exists: boolean;
  emails: string[];
  loggedIn: boolean;
  active: boolean;
  cdpPort: number;
  projectUrl?: string;
}

interface SessionStatus {
  cdpUp: boolean;
  cdpPort: number;
  profile: string;
  profileDir: string;
  emails?: string[];
  loggedIn: boolean;
  projectOpen: boolean;
  ready: boolean;
  currentUrl?: string;
  needsAction: string;
  cooldown?: { active: boolean; remainingSeconds: number };
}

interface PanelState {
  activeProfile: string;
  hideChrome?: boolean;
  profiles: ProfileRecord[];
  session: SessionStatus;
}

const app = new App({ name: "Image Gen Free", version: "1.0.0" }, {});
const root = document.getElementById("root") as HTMLDivElement;

let state: PanelState | null = null;
let busy = false;
let noticeText = "";
let noticeKind: "info" | "ok" | "err" = "info";
let lastGeneratedFiles: string[] = [];
let creditsText = "";
let genTab: "image" | "video" = "image";

function escapeHtml(text: string): string {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function setNotice(text: string, kind: "info" | "ok" | "err" = "info"): void {
  noticeText = text;
  noticeKind = kind;
  render();
}

function extractStructured(result: unknown): Record<string, unknown> | null {
  if (!result || typeof result !== "object") return null;
  const r = result as Record<string, unknown>;
  if (r.structuredContent && typeof r.structuredContent === "object") {
    return r.structuredContent as Record<string, unknown>;
  }
  if (Array.isArray(r.content)) {
    for (const item of r.content) {
      if (item && typeof item === "object" && "text" in item) {
        try {
          const parsed = JSON.parse(String((item as { text: unknown }).text));
          if (parsed && typeof parsed === "object") return parsed as Record<string, unknown>;
        } catch {
          // Bỏ qua block không phải JSON.
        }
      }
    }
  }
  return null;
}

function applyPanelPayload(payload: Record<string, unknown> | null): void {
  if (!payload) return;
  if (Array.isArray(payload.profiles) && payload.session && typeof payload.session === "object") {
    state = {
      activeProfile: String(payload.activeProfile || "default"),
      hideChrome: Boolean(payload.hideChrome),
      profiles: payload.profiles as ProfileRecord[],
      session: payload.session as SessionStatus,
    };
  }
}

async function refreshState(silent = false): Promise<void> {
  busy = true;
  if (!silent) setNotice("Đang kiểm tra trạng thái Chrome & profile...", "info");
  try {
    const res = await app.callServerTool({ name: "app_get_panel_state", arguments: {} });
    applyPanelPayload(extractStructured(res));
    if (!silent) setNotice("Đã cập nhật trạng thái mới nhất.", "ok");
  } catch (err) {
    setNotice(`Lỗi kiểm tra trạng thái: ${String(err)}`, "err");
  } finally {
    busy = false;
    render();
  }
}

async function selectProfile(profileName: string): Promise<void> {
  busy = true;
  setNotice(`Đang chuyển sang profile "${profileName}"...`, "info");
  try {
    const res = await app.callServerTool({
      name: "app_select_profile",
      arguments: { profile: profileName },
    });
    applyPanelPayload(extractStructured(res));
    setNotice(`Đã chuyển sang profile "${profileName}".`, "ok");
  } catch (err) {
    setNotice(`Không thể chuyển profile: ${String(err)}`, "err");
  } finally {
    busy = false;
    render();
  }
}

async function loginProfile(profileName: string): Promise<void> {
  busy = true;
  setNotice(`Đang mở Chrome Google Flow cho profile "${profileName}"...`, "info");
  try {
    const res = await app.callServerTool({
      name: "flow_image_login",
      arguments: { profile: profileName, wait_for_login: false },
    });
    const data = extractStructured(res);
    const msg = data?.message ? String(data.message) : `Đã mở Chrome cho profile "${profileName}".`;
    await refreshState(true);
    setNotice(msg, data?.ready ? "ok" : "info");
  } catch (err) {
    setNotice(`Lỗi mở Chrome đăng nhập: ${String(err)}`, "err");
  } finally {
    busy = false;
    render();
  }
}

async function saveProjectUrl(profileName: string, projectUrl: string): Promise<void> {
  busy = true;
  setNotice(`Đang lưu Project URL cho profile "${profileName}"...`, "info");
  try {
    const res = await app.callServerTool({
      name: "app_save_profile_project_url",
      arguments: { profile: profileName, project_url: projectUrl.trim() },
    });
    applyPanelPayload(extractStructured(res));
    setNotice(`Đã lưu Project URL cho profile "${profileName}".`, "ok");
  } catch (err) {
    setNotice(`Lỗi lưu Project URL: ${String(err)}`, "err");
  } finally {
    busy = false;
    render();
  }
}

async function runQuickGenerate(prompt: string, aspectRatio: string, bgMode: string): Promise<void> {
  if (!prompt.trim()) {
    setNotice("Vui lòng nhập mô tả ảnh (prompt) trước khi tạo.", "err");
    return;
  }
  busy = true;
  setNotice("Đang gửi yêu cầu tạo ảnh miễn phí tới Google Flow (15–45s)...", "info");
  try {
    const res = await app.callServerTool({
      name: "flow_image_generate",
      arguments: {
        prompt: prompt.trim(),
        aspect_ratio: aspectRatio,
        background_mode: bgMode,
        variants: 1,
        wait: true,
      },
    });
    const data = extractStructured(res);
    const job = (data?.job || {}) as Record<string, unknown>;
    if (data?.ok && Array.isArray(job.files)) {
      lastGeneratedFiles = job.files.map(String);
      setNotice(`Tạo ảnh thành công (${lastGeneratedFiles.length} file).`, "ok");
    } else {
      setNotice(String(job.error || "Tạo ảnh thất bại."), "err");
    }
  } catch (err) {
    setNotice(`Lỗi khi tạo ảnh: ${String(err)}`, "err");
  } finally {
    busy = false;
    render();
  }
}

async function toggleHideChrome(): Promise<void> {
  const nextVal = !Boolean(state?.hideChrome);
  busy = true;
  setNotice(nextVal ? "Đang bật chế độ ẩn cửa sổ Chrome..." : "Đang tắt chế độ ẩn cửa sổ Chrome...", "info");
  try {
    const res = await app.callServerTool({
      name: "app_set_hide_chrome",
      arguments: { hidden: nextVal },
    });
    applyPanelPayload(extractStructured(res));
    setNotice(
      nextVal
        ? "Đã bật chế độ ẩn cửa sổ Chrome (chạy ngầm ngoài màn hình, không cướp focus)."
        : "Đã tắt chế độ ẩn cửa sổ Chrome (hiện bình thường khi chạy).",
      "ok"
    );
  } catch (err) {
    setNotice(`Lỗi đổi chế độ ẩn Chrome: ${String(err)}`, "err");
  } finally {
    busy = false;
    render();
  }
}

async function checkCredits(): Promise<void> {
  busy = true;
  setNotice("Đang đọc số dư credits trực tiếp từ Google Flow...", "info");
  try {
    const res = await app.callServerTool({ name: "flow_account_credits", arguments: {} });
    const data = extractStructured(res);
    if (data?.ok) {
      const rem = data.creditsRemaining ?? "?";
      const plan = data.plan ? ` · ${String(data.plan)}` : "";
      creditsText = `${rem} credits${plan}`;
      setNotice(`Số dư hiện tại: ${creditsText}`, "ok");
    } else {
      setNotice(String(data?.error || "Không đọc được credits (hãy mở Chrome vào Project trước)."), "err");
    }
  } catch (err) {
    setNotice(`Lỗi đọc credits: ${String(err)}`, "err");
  } finally {
    busy = false;
    render();
  }
}

async function runVideoAction(
  prompt: string,
  aspectRatio: string,
  model: string,
  duration: number,
  resolution: string,
  maxCredits: number,
  dryRun: boolean
): Promise<void> {
  if (!dryRun && !prompt.trim()) {
    setNotice("Vui lòng nhập mô tả video (prompt) trước khi tạo.", "err");
    return;
  }
  busy = true;
  setNotice(
    dryRun
      ? "Đang đọc báo giá credits trực tiếp từ Google Flow..."
      : "Đang gửi yêu cầu tạo Video (có kiểm soát max_credits)...",
    "info"
  );
  try {
    const res = await app.callServerTool({
      name: "flow_video_generate",
      arguments: {
        prompt: prompt.trim() || "preview quote",
        aspect_ratio: aspectRatio,
        model,
        duration,
        resolution,
        max_credits: maxCredits,
        dry_run_quote: dryRun,
        wait: !dryRun,
      },
    });
    const data = extractStructured(res);
    if (dryRun) {
      const q = data?.quotedCredits ?? "?";
      const okBudget = data?.withinBudget ? "Trong hạn mức" : "VƯỢT hạn mức max_credits";
      setNotice(`Báo giá thực tế từ Flow: ${q} credits (${okBudget}). Chưa trừ credit nào.`, data?.withinBudget ? "ok" : "err");
    } else {
      const job = (data?.job || {}) as Record<string, unknown>;
      if (data?.ok && Array.isArray(job.files)) {
        lastGeneratedFiles = job.files.map(String);
        setNotice(`Tạo video thành công (${lastGeneratedFiles.length} file).`, "ok");
      } else {
        setNotice(String(job.error || "Tạo video thất bại."), "err");
      }
    }
  } catch (err) {
    setNotice(`Lỗi thao tác video: ${String(err)}`, "err");
  } finally {
    busy = false;
    render();
  }
}

function statusBadgeHtml(session: SessionStatus): string {
  if (session.ready) return '<span class="badge ok">Sẵn sàng tạo ảnh</span>';
  if (session.needsAction === "WRONG_ACCOUNT_OR_PROJECT_404") {
    return '<span class="badge err">Lệch tài khoản / Project 404</span>';
  }
  if (session.needsAction === "OPEN_PROJECT") {
    return '<span class="badge warn">Đã đăng nhập · Cần mở Project</span>';
  }
  if (session.needsAction === "SIGN_IN") {
    return '<span class="badge warn">Cần đăng nhập Google Flow</span>';
  }
  return '<span class="badge">Chưa mở Chrome Flow</span>';
}

function render(): void {
  if (!state) {
    root.innerHTML = `<div class="card"><p style="margin:0">Đang kết nối tới máy chủ Image Gen Free...</p></div>`;
    return;
  }

  const activeObj = state.profiles.find((p) => p.active) || state.profiles[0];
  const activeUrl = activeObj?.projectUrl || "";

  const profilesHtml = state.profiles
    .map((p) => {
      const emailText = p.emails.length > 0 ? p.emails.join(", ") : "Chưa đăng nhập Google";
      const badge = p.active ? '<span class="badge info">Đang dùng</span>' : "";
      const loginBadge = p.loggedIn
        ? '<span class="badge ok">Đã đăng nhập</span>'
        : '<span class="badge">Trống</span>';
      return `
        <div class="profile-item ${p.active ? "active" : ""}">
          <div class="profile-meta">
            <div class="profile-name">${escapeHtml(p.name)} ${badge} ${loginBadge}</div>
            <div class="profile-sub">${escapeHtml(emailText)} · CDP :${p.cdpPort}</div>
            ${p.projectUrl ? `<div class="profile-sub">Project: ${escapeHtml(p.projectUrl)}</div>` : ""}
          </div>
          <div class="row">
            ${
              p.active
                ? ""
                : `<button data-action="select" data-profile="${escapeHtml(p.name)}" ${busy ? "disabled" : ""}>Chọn dùng</button>`
            }
            <button class="${p.active ? "primary" : ""}" data-action="login" data-profile="${escapeHtml(p.name)}" ${busy ? "disabled" : ""}>
              ${p.loggedIn ? "Mở Chrome" : "Đăng nhập"}
            </button>
          </div>
        </div>
      `;
    })
    .join("");

  const filesHtml =
    lastGeneratedFiles.length > 0
      ? `<div class="file-list">
          ${lastGeneratedFiles
            .map(
              (f) => `<div class="file-item"><span>${escapeHtml(f)}</span></div>`
            )
            .join("")}
        </div>`
      : "";

  root.innerHTML = `
    <div class="header">
      <div class="title-group">
        <h1>Image Gen Free — Google Flow</h1>
        <p>Tạo ảnh miễn phí không cần API key · Quản lý đa tài khoản Chrome Profile</p>
      </div>
      <div class="row">
        ${creditsText ? `<span class="badge info">${escapeHtml(creditsText)}</span>` : ""}
        ${statusBadgeHtml(state.session)}
        <button id="btn-hide-chrome" class="${state.hideChrome ? "primary" : ""}" ${busy ? "disabled" : ""}>
          ${state.hideChrome ? "Đang ẩn Chrome" : "Ẩn Chrome"}
        </button>
        <button id="btn-credits" ${busy ? "disabled" : ""}>Xem Credits</button>
        <button id="btn-refresh" ${busy ? "disabled" : ""}>Làm mới</button>
      </div>
    </div>

    <div class="status-bar ${noticeText ? "show" : ""} ${noticeKind}">
      ${escapeHtml(noticeText)}
    </div>

    <div class="card">
      <div class="card-head">
        <h2 class="card-title">1. Quản lý Chrome Profile & Đăng nhập</h2>
        <button id="btn-open-flow">Mở flow.google.com ↗</button>
      </div>
      <div class="profiles-list">${profilesHtml}</div>
      <div class="input-row">
        <input id="input-new-profile" type="text" placeholder="Tên profile mới (vd: personal, work, game)..." ${busy ? "disabled" : ""} />
        <button id="btn-create-profile" class="primary" ${busy ? "disabled" : ""}>+ Tạo & Đăng nhập</button>
      </div>
    </div>

    <div class="card">
      <div class="card-head">
        <h2 class="card-title">2. Project URL cho profile "${escapeHtml(activeObj?.name || "default")}"</h2>
      </div>
      <div class="input-row">
        <input id="input-project-url" type="text" value="${escapeHtml(activeUrl)}" placeholder="https://flow.google.com/project/..." ${busy ? "disabled" : ""} />
        <button id="btn-save-url" ${busy ? "disabled" : ""}>Lưu URL</button>
      </div>
    </div>

    <div class="card">
      <div class="card-head">
        <h2 class="card-title">3. Tạo nhanh (${genTab === "image" ? "Ảnh miễn phí · 0 credits" : "Video · Tính credits"})</h2>
        <div class="row">
          <button id="tab-image" class="${genTab === "image" ? "primary" : ""}" ${busy ? "disabled" : ""}>Ảnh (0 cr)</button>
          <button id="tab-video" class="${genTab === "video" ? "primary" : ""}" ${busy ? "disabled" : ""}>Video (Credits)</button>
        </div>
      </div>
      <textarea id="input-prompt" placeholder="${genTab === "image" ? "Mô tả ảnh cần tạo (nên viết bằng tiếng Anh rõ nét)..." : "Mô tả cảnh video (1 cú máy, 1 hành động rõ ràng, timeline từng giây nếu có thoại)..."} " ${busy ? "disabled" : ""}></textarea>
      ${
        genTab === "image"
          ? `<div class="grid-2">
              <select id="select-aspect" ${busy ? "disabled" : ""}>
                <option value="1:1">Tỉ lệ 1:1 (Vuông / Icon)</option>
                <option value="16:9">Tỉ lệ 16:9 (Ngang / Banner)</option>
                <option value="9:16">Tỉ lệ 9:16 (Dọc / Poster)</option>
                <option value="4:3">Tỉ lệ 4:3</option>
                <option value="3:4">Tỉ lệ 3:4</option>
              </select>
              <select id="select-bg" ${busy ? "disabled" : ""}>
                <option value="none">Nền tự do (theo prompt)</option>
                <option value="transparent">Tách nền trong suốt (PNG alpha)</option>
                <option value="white">Nền trắng phẳng (#FFFFFF)</option>
                <option value="green">Nền xanh lá tách nền (#00FF00)</option>
              </select>
            </div>
            <div class="row">
              <button id="btn-generate" class="primary" ${busy ? "disabled" : ""}>Tạo ảnh miễn phí</button>
            </div>`
          : `<div class="grid-2">
              <select id="vid-model" ${busy ? "disabled" : ""}>
                <option value="Omni">Omni Flash (Mới nhất · Rẻ nhất)</option>
                <option value="Veo 3.1 - Lite">Veo 3.1 - Lite</option>
                <option value="Veo 3.1 - Fast">Veo 3.1 - Fast (Gói Pro)</option>
                <option value="Veo 3.1 - Quality">Veo 3.1 - Quality (Gói Pro)</option>
              </select>
              <select id="vid-aspect" ${busy ? "disabled" : ""}>
                <option value="16:9">Tỉ lệ 16:9 (Ngang)</option>
                <option value="9:16">Tỉ lệ 9:16 (Dọc)</option>
              </select>
            </div>
            <div class="grid-2">
              <select id="vid-dur" ${busy ? "disabled" : ""}>
                <option value="4">4 giây (4s)</option>
                <option value="6">6 giây (6s)</option>
                <option value="8">8 giây (8s)</option>
                <option value="10">10 giây (10s)</option>
              </select>
              <select id="vid-res" ${busy ? "disabled" : ""}>
                <option value="720p">720p (Chuẩn)</option>
                <option value="360p">360p (Tiết kiệm credits)</option>
              </select>
            </div>
            <div class="input-row">
              <input id="vid-max-credits" type="text" value="25" placeholder="Trần max_credits (vd: 25)" ${busy ? "disabled" : ""} />
              <button id="btn-quote-video" ${busy ? "disabled" : ""}>Xem báo giá credits</button>
              <button id="btn-gen-video" class="primary" ${busy ? "disabled" : ""}>Tạo Video</button>
            </div>`
      }
      ${filesHtml}
    </div>
  `;

  root.querySelector("#btn-refresh")?.addEventListener("click", () => void refreshState());
  root.querySelector("#btn-hide-chrome")?.addEventListener("click", () => void toggleHideChrome());
  root.querySelector("#btn-credits")?.addEventListener("click", () => void checkCredits());
  root.querySelector("#tab-image")?.addEventListener("click", () => { genTab = "image"; render(); });
  root.querySelector("#tab-video")?.addEventListener("click", () => { genTab = "video"; render(); });
  root.querySelector("#btn-open-flow")?.addEventListener("click", () => {
    void app.openLink({ url: "https://flow.google.com/" });
  });

  root.querySelectorAll<HTMLButtonElement>("button[data-action='select']").forEach((btn) => {
    btn.addEventListener("click", () => {
      const pname = btn.dataset.profile || "";
      if (pname) void selectProfile(pname);
    });
  });

  root.querySelectorAll<HTMLButtonElement>("button[data-action='login']").forEach((btn) => {
    btn.addEventListener("click", () => {
      const pname = btn.dataset.profile || "";
      if (pname) void loginProfile(pname);
    });
  });

  root.querySelector("#btn-create-profile")?.addEventListener("click", () => {
    const input = root.querySelector("#input-new-profile") as HTMLInputElement | null;
    const name = (input?.value || "").trim();
    if (!name) {
      setNotice("Hãy nhập tên cho profile mới (vd: personal, work).", "err");
      return;
    }
    void loginProfile(name);
  });

  root.querySelector("#btn-save-url")?.addEventListener("click", () => {
    const input = root.querySelector("#input-project-url") as HTMLInputElement | null;
    const url = (input?.value || "").trim();
    if (activeObj) void saveProjectUrl(activeObj.name, url);
  });

  root.querySelector("#btn-generate")?.addEventListener("click", () => {
    const promptEl = root.querySelector("#input-prompt") as HTMLTextAreaElement | null;
    const aspectEl = root.querySelector("#select-aspect") as HTMLSelectElement | null;
    const bgEl = root.querySelector("#select-bg") as HTMLSelectElement | null;
    void runQuickGenerate(
      promptEl?.value || "",
      aspectEl?.value || "1:1",
      bgEl?.value || "none"
    );
  });

  const bindVideoBtn = (selector: string, dryRun: boolean) => {
    root.querySelector(selector)?.addEventListener("click", () => {
      const promptEl = root.querySelector("#input-prompt") as HTMLTextAreaElement | null;
      const modelEl = root.querySelector("#vid-model") as HTMLSelectElement | null;
      const aspectEl = root.querySelector("#vid-aspect") as HTMLSelectElement | null;
      const durEl = root.querySelector("#vid-dur") as HTMLSelectElement | null;
      const resEl = root.querySelector("#vid-res") as HTMLSelectElement | null;
      const maxEl = root.querySelector("#vid-max-credits") as HTMLInputElement | null;
      void runVideoAction(
        promptEl?.value || "",
        aspectEl?.value || "16:9",
        modelEl?.value || "Omni",
        Number(durEl?.value || "4"),
        resEl?.value || "720p",
        Number(maxEl?.value || "25"),
        dryRun
      );
    });
  };
  bindVideoBtn("#btn-quote-video", true);
  bindVideoBtn("#btn-gen-video", false);
}

// Đăng ký toàn bộ handler TRƯỚC khi gọi app.connect() theo đúng chuẩn MCP Apps.
app.ontoolinput = () => {
  if (!state) render();
};

app.ontoolresult = (result) => {
  applyPanelPayload(extractStructured(result));
  render();
};

app.onhostcontextchanged = (ctx) => {
  if (ctx.theme) applyDocumentTheme(ctx.theme);
  if (ctx.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
};

async function bootstrap(): Promise<void> {
  await app.connect();
  const ctx = app.getHostContext();
  if (ctx?.theme) applyDocumentTheme(ctx.theme);
  if (ctx?.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
  if (!state) {
    await refreshState(true);
  }
}

void bootstrap();
