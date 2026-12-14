import { build } from "esbuild";
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const distDir = resolve(__dirname, "dist");
mkdirSync(distDir, { recursive: true });

const result = await build({
  entryPoints: [resolve(__dirname, "src/panel.ts")],
  bundle: true,
  format: "iife",
  minify: true,
  write: false,
  target: ["es2022"],
});

const bundledJs = result.outputFiles[0].text;

const html = `<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Image Gen Free — Google Flow</title>
  <style>
    :root {
      --bg-1: var(--color-background-primary, #111317);
      --bg-2: var(--color-background-secondary, #181c22);
      --bg-3: var(--color-background-tertiary, #222731);
      --tx-1: var(--color-text-primary, #f3f4f6);
      --tx-2: var(--color-text-secondary, #9ca3af);
      --tx-3: var(--color-text-tertiary, #6b7280);
      --bd-1: var(--color-border-primary, rgba(255, 255, 255, 0.12));
      --bd-2: var(--color-border-secondary, rgba(255, 255, 255, 0.08));
      --info: var(--color-text-info, #38bdf8);
      --ok: var(--color-text-success, #34d399);
      --warn: var(--color-text-warning, #fbbf24);
      --err: var(--color-text-danger, #f87171);
      --font: var(--font-sans, system-ui, -apple-system, Segoe UI, Roboto, sans-serif);
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 16px;
      background: var(--bg-1);
      color: var(--tx-1);
      font-family: var(--font);
      font-size: 13px;
      line-height: 1.45;
    }
    .wrap { max-width: 780px; margin: 0 auto; display: flex; flex-direction: column; gap: 14px; }
    .header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding-bottom: 10px;
      border-bottom: 1px solid var(--bd-1);
    }
    .title-group h1 { margin: 0; font-size: 16px; font-weight: 600; letter-spacing: -0.01em; }
    .title-group p { margin: 2px 0 0; color: var(--tx-2); font-size: 12px; }
    .row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .card {
      background: var(--bg-2);
      border: 1px solid var(--bd-1);
      border-radius: 10px;
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .card-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
    }
    .card-title { margin: 0; font-size: 13px; font-weight: 600; }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      font-size: 11px;
      font-weight: 500;
      padding: 2px 8px;
      border-radius: 999px;
      border: 1px solid var(--bd-1);
      background: var(--bg-3);
      color: var(--tx-2);
    }
    .badge.ok { color: var(--ok); border-color: color-mix(in srgb, var(--ok) 40%, transparent); }
    .badge.warn { color: var(--warn); border-color: color-mix(in srgb, var(--warn) 40%, transparent); }
    .badge.err { color: var(--err); border-color: color-mix(in srgb, var(--err) 40%, transparent); }
    .badge.info { color: var(--info); border-color: color-mix(in srgb, var(--info) 40%, transparent); }
    .profiles-list { display: flex; flex-direction: column; gap: 8px; }
    .profile-item {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 10px 12px;
      border-radius: 8px;
      border: 1px solid var(--bd-2);
      background: var(--bg-1);
    }
    .profile-item.active { border-color: var(--info); }
    .profile-meta { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
    .profile-name { font-weight: 600; display: flex; align-items: center; gap: 6px; }
    .profile-sub { font-size: 12px; color: var(--tx-2); word-break: break-all; }
    input[type="text"], textarea, select {
      width: 100%;
      padding: 7px 10px;
      border-radius: 7px;
      border: 1px solid var(--bd-1);
      background: var(--bg-1);
      color: var(--tx-1);
      font-family: inherit;
      font-size: 13px;
      outline: none;
    }
    input[type="text"]:focus, textarea:focus, select:focus {
      border-color: var(--info);
    }
    textarea { min-height: 68px; resize: vertical; }
    button {
      padding: 6px 12px;
      border-radius: 7px;
      border: 1px solid var(--bd-1);
      background: var(--bg-3);
      color: var(--tx-1);
      font-family: inherit;
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
      white-space: nowrap;
    }
    button:hover:not(:disabled) { border-color: var(--info); }
    button.primary {
      background: #0284c7;
      border-color: #0284c7;
      color: #ffffff;
    }
    button.primary:hover:not(:disabled) { background: #0369a1; }
    button:disabled { opacity: 0.55; cursor: not-allowed; }
    .input-row { display: flex; gap: 8px; align-items: center; }
    .input-row > input { flex: 1; }
    .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
    .status-bar {
      font-size: 12px;
      padding: 8px 10px;
      border-radius: 7px;
      background: var(--bg-3);
      color: var(--tx-2);
      border: 1px solid var(--bd-2);
      display: none;
    }
    .status-bar.show { display: block; }
    .status-bar.err { color: var(--err); }
    .status-bar.ok { color: var(--ok); }
    .file-list { display: flex; flex-direction: column; gap: 6px; margin-top: 4px; }
    .file-item {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 6px 8px;
      border-radius: 6px;
      background: var(--bg-1);
      border: 1px solid var(--bd-2);
      font-size: 12px;
      word-break: break-all;
    }
  </style>
</head>
<body>
  <div id="root" class="wrap">Đang tải Image Gen Free...</div>
  <script>${bundledJs}</script>
</body>
</html>
`;

const outFile = resolve(distDir, "panel.html");
writeFileSync(outFile, html, "utf8");
console.log("Built MCP App HTML:", outFile, `(${html.length} bytes)`);
