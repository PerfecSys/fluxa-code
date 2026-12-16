// Printing: a page made for paper in a hidden frame, then the system's print dialog — where a
// printer, or "Save as PDF", is chosen. printPage: HTML of our own (code, a query's result, a
// document); printUrl: one of the editor's pages once it says it's ready (the book's pages).
// Plugins reach these through ctx.app.print.

let frame = null; // the last one, kept until the next print: the dialog may still be reading it

export const escapeHtml = (text) => String(text ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function newFrame() {
  frame?.remove();
  frame = document.createElement("iframe");
  frame.className = "ce-print-frame";
  frame.setAttribute("aria-hidden", "true");
  frame.tabIndex = -1;
  // off screen but laid out at a real size (page layouts measure it), never hidden — a
  // hidden frame may print blank
  Object.assign(frame.style, {
    position: "fixed", left: "-12000px", top: "0", width: "1100px", height: "800px",
    border: "0", opacity: "0", pointerEvents: "none",
  });
  document.body.appendChild(frame);
  return frame;
}

const loaded = (f) => new Promise((resolve) => f.addEventListener("load", resolve, { once: true }));

// To the print dialog. A cancelable "ce:print" event goes first: a listener that cancels it
// takes the frame instead (the tests look at the page there).
function send(f) {
  if (!window.dispatchEvent(new CustomEvent("ce:print", { cancelable: true, detail: { frame: f } }))) return;
  f.contentWindow.focus();
  f.contentWindow.print();
}

// body: the page's HTML; css: its styles; links: stylesheets to load (the app's own URLs).
export async function printPage({ title, body, css = "", links = [], lang = document.documentElement.lang || "pt-BR" }) {
  const f = newFrame();
  const done = loaded(f);
  f.srcdoc = `<!doctype html><html lang="${escapeHtml(lang)}"><head><meta charset="utf-8">`
    + `<base href="${location.origin}/"><title>${escapeHtml(title)}</title>`
    + links.map((href) => `<link rel="stylesheet" href="${escapeHtml(href)}">`).join("")
    + `<style>${css}</style></head><body>${body}</body></html>`;
  await done;
  await f.contentDocument.fonts?.ready;
  send(f);
}

// ready(window) → true when the page is ready to print, a text when it failed, else false.
export async function printUrl(url, { ready = () => true, timeout = 180_000 } = {}) {
  const f = newFrame();
  const done = loaded(f);
  f.src = url;
  await done;
  const started = Date.now();
  for (;;) {
    const state = ready(f.contentWindow);
    if (state === true) break;
    if (typeof state === "string") throw new Error(state);
    if (Date.now() - started > timeout) throw new Error("timeout");
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  await f.contentDocument.fonts?.ready;
  send(f);
}

// --- the code editor's text --------------------------------------------------------------

const CODE_CSS = `
@page { margin: 14mm 12mm; }
body { margin: 0; color: #111; font: 10pt/1.4 system-ui, sans-serif; }
.pc-head { display: flex; justify-content: space-between; gap: 2em; padding-bottom: 6pt; margin-bottom: 8pt;
  border-bottom: 1px solid #bbb; font-size: 9pt; color: #444; }
.pc-head b { color: #111; word-break: break-all; }
.pc-code { font: 8.5pt/1.45 "JetBrains Mono", "Cascadia Mono", Consolas, monospace; background: none; }
.pc-line { display: flex; break-inside: avoid; }
.pc-no { flex: none; padding-right: 1.2em; text-align: right; color: #999; }
.pc-text { flex: 1; min-width: 0; white-space: pre-wrap; overflow-wrap: anywhere; }
`;

// A text as printed code: CodeMirror's colors for its mode, line numbers from firstLine.
export function codePage({ path, text, mode, firstLine = 1, tabSize = 4, when = new Date() }) {
  const CM = window.CodeMirror;
  const lines = [[]];
  const add = (token, style) => {
    if (token === "\n") { lines.push([]); return; }
    const html = escapeHtml(token);
    lines[lines.length - 1].push(style ? `<span class="${style.replace(/\S+/g, "cm-$&")}">${html}</span>` : html);
  };
  try {
    CM.runMode(text, mode, add);
  } catch {
    lines.length = 0;
    text.split("\n").forEach((line) => lines.push([escapeHtml(line)]));
  }
  if (lines.length > 1 && !lines[lines.length - 1].length && text.endsWith("\n")) lines.pop();
  const width = String(firstLine + lines.length - 1).length;
  const body = `<header class="pc-head"><b>${escapeHtml(path)}</b><span>${escapeHtml(when.toLocaleString(document.documentElement.lang || undefined))}</span></header>`
    + `<div class="pc-code cm-s-default" style="tab-size:${tabSize}">`
    + lines.map((parts, i) => `<div class="pc-line"><span class="pc-no" style="width:${width}ch">${firstLine + i}</span>`
      + `<span class="pc-text">${parts.join("") || " "}</span></div>`).join("")
    + "</div>";
  return { title: path, body, css: CODE_CSS, links: ["/assets/codemirror/codemirror.min.css"] };
}
