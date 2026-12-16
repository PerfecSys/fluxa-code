import { h, safeUrl, useI18n } from "/dist/fluxaway.js";

// Minimal, streaming-tolerant markdown → vdom renderer for the assistants' messages.
// Builds vdom directly (no innerHTML), so model output can't inject HTML.
// An unclosed ``` fence (mid-stream) renders as a code block in progress; a table, as soon as
// its row of dashes arrives.

const MODE_BY_LANG = {
  python: "python", py: "python",
  javascript: "javascript", js: "javascript", jsx: "javascript",
  typescript: "javascript", ts: "javascript", tsx: "javascript",
  json: "application/json",
  css: "css", html: "htmlmixed", xml: "xml", svg: "xml",
  markdown: "markdown", md: "markdown",
  bash: "shell", sh: "shell", shell: "shell", zsh: "shell",
  yaml: "yaml", yml: "yaml", sql: "sql",
  go: "go", golang: "go", rust: "rust", rs: "rust",
  c: "text/x-csrc", h: "text/x-csrc", cpp: "text/x-c++src", cc: "text/x-c++src",
  java: "text/x-java", cs: "text/x-csharp", kotlin: "text/x-kotlin", kt: "text/x-kotlin",
  dockerfile: "dockerfile",
};

// Syntax-highlight `code` with CodeMirror's runMode addon (same modes and
// theme as the editor). Falls back to plain text when unavailable.
function highlightCode(code, lang) {
  const CM = window.CodeMirror;
  const mode = MODE_BY_LANG[(lang || "").toLowerCase()];
  if (!CM?.runMode || !mode) return [code];
  const parts = [];
  try {
    CM.runMode(code, mode, (token, style) => {
      parts.push(style
        ? h("span", { key: parts.length, className: style.split(" ").map((s) => `cm-${s}`).join(" ") }, token)
        : token);
    });
  } catch {
    return [code];
  }
  return parts;
}

function copyCode(event, code, copiedLabel) {
  const btn = event.currentTarget;
  navigator.clipboard?.writeText(code).then(() => {
    const original = btn.textContent;
    btn.textContent = copiedLabel;
    setTimeout(() => { btn.textContent = original; }, 1200);
  });
}

function CodeBlock({ code, lang }) {
  const { t } = useI18n();
  return h("div", { className: "ce-md-code" },
    h("div", { className: "ce-md-code-bar" },
      h("span", { className: "ce-md-code-lang" }, lang || t("assistant.plainText")),
      h("button", {
        type: "button",
        className: "ce-md-code-copy",
        onClick: (e) => copyCode(e, code, t("assistant.copied")),
      }, t("assistant.copy")),
    ),
    h("pre", { className: "ce-md-code-body cm-s-material-darker" }, highlightCode(code, lang)),
  );
}

// Inline spans: `code`, **bold**, *italic*, [label](http…). No nesting.
const INLINE_RE = /(`[^`\n]+`)|(\*\*[^*\n]+\*\*)|(\*[^*\n]+\*)|\[([^\]\n]+)\]\((https?:\/\/[^)\s]+)\)/g;

// `line`: which line of the block this is. The spans of every line of a paragraph are siblings,
// and two lines have spans at the same column (the rows of a list of values): without the line
// in the key they'd share it, and a message that grows as it streams would lose them.
function renderInline(text, line = 0) {
  const out = [];
  let last = 0;
  let m;
  INLINE_RE.lastIndex = 0;
  while ((m = INLINE_RE.exec(text)) !== null) {
    const key = `${line}:${m.index}`;
    if (m.index > last) out.push(text.slice(last, m.index));
    if (m[1]) out.push(h("code", { key, className: "ce-md-inline-code" }, m[1].slice(1, -1)));
    else if (m[2]) out.push(h("strong", { key }, m[2].slice(2, -2)));
    else if (m[3]) out.push(h("em", { key }, m[3].slice(1, -1)));
    // A model can write [x](javascript:...): only safe URLs become links.
    else out.push(h("a", { key, href: safeUrl(m[5], "#"), target: "_blank", rel: "noopener noreferrer" }, m[4]));
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

// A table, as the models write one (GitHub's): a row of cells between pipes, then a row of
// dashes — `:` on a side aligns the column — then the rows.
const TABLE_RULE = /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/;

// The cells of a row: a pipe inside `code`, or after a backslash, is the cell's own.
function tableCells(line) {
  const text = line.trim().replace(/^\|/, "").replace(/(?<!\\)\|$/, "");
  const cells = [];
  let cell = "";
  let code = false;
  for (let k = 0; k < text.length; k += 1) {
    const c = text[k];
    if (c === "\\" && text[k + 1] === "|") { cell += "|"; k += 1; }
    else if (c === "|" && !code) { cells.push(cell.trim()); cell = ""; }
    else { if (c === "`") code = !code; cell += c; }
  }
  cells.push(cell.trim());
  return cells;
}

const isTableStart = (lines, i) => lines[i].includes("|") && i + 1 < lines.length
  && lines[i + 1].includes("|") && TABLE_RULE.test(lines[i + 1])
  && tableCells(lines[i]).length === tableCells(lines[i + 1]).length;

function renderTable(head, rule, rows, key) {
  const align = rule.map((r) => (r.endsWith(":") ? (r.startsWith(":") ? "center" : "right") : null));
  const cell = (tag, text, k) => h(tag, { key: k, style: align[k] ? { textAlign: align[k] } : undefined }, renderInline(text));
  // its own box: a wide table scrolls there, and the conversation keeps its width
  return h("div", { key, className: "ce-md-table-box" },
    h("table", { className: "ce-md-table" },
      h("thead", null, h("tr", null, head.map((text, k) => cell("th", text, k)))),
      h("tbody", null, rows.map((row, n) => h("tr", { key: n }, head.map((_, k) => cell("td", row[k] ?? "", k))))),
    ));
}

// Newlines inside a paragraph become <br> so the model's line breaks survive.
function renderParagraphLines(lines, key) {
  const children = [];
  lines.forEach((line, i) => {
    if (i > 0) children.push(h("br", { key: `br-${i}` }));
    children.push(...renderInline(line, i));
  });
  return h("p", { key, className: "ce-md-p" }, children);
}

const FENCE = /^(\s*)```(\S*)\s*$/;

export function renderMarkdown(text) {
  const lines = (text ?? "").split("\n");
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    // A fence may come indented — the code of a list item: its lines lose that indentation.
    const fence = line.match(FENCE);

    if (fence) {
      const [, indent, lang] = fence;
      const code = [];
      i += 1;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) {
        code.push(lines[i].startsWith(indent) ? lines[i].slice(indent.length) : lines[i].trimStart());
        i += 1;
      }
      i += 1; // skip the closing fence (or run past EOF while streaming)
      blocks.push(h(CodeBlock, { key: blocks.length, code: code.join("\n"), lang }));
      continue;
    }

    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    if (heading) {
      const level = Math.min(heading[1].length + 2, 6); // #→h3 … ####→h6 (chat-sized)
      blocks.push(h(`h${level}`, { key: blocks.length, className: "ce-md-h" }, renderInline(heading[2])));
      i += 1;
      continue;
    }

    const bullet = /^\s*[-*]\s+/;
    const ordered = /^\s*\d+[.)]\s+/;
    if (bullet.test(line) || ordered.test(line)) {
      const isOrdered = ordered.test(line);
      const marker = isOrdered ? ordered : bullet;
      const items = [];
      while (i < lines.length && marker.test(lines[i])) {
        items.push(h("li", { key: items.length }, renderInline(lines[i].replace(marker, ""))));
        i += 1;
      }
      blocks.push(h(isOrdered ? "ol" : "ul", { key: blocks.length, className: "ce-md-list" }, items));
      continue;
    }

    if (line.trim() === "") {
      i += 1;
      continue;
    }

    // Mid-stream, the header alone is a paragraph line until the row of dashes arrives.
    if (isTableStart(lines, i)) {
      const head = tableCells(line);
      const rule = tableCells(lines[i + 1]);
      const rows = [];
      i += 2;
      while (i < lines.length && lines[i].trim() !== "" && lines[i].includes("|")) {
        rows.push(tableCells(lines[i]));
        i += 1;
      }
      blocks.push(renderTable(head, rule, rows, blocks.length));
      continue;
    }

    // Paragraph: consecutive plain lines up to a blank line or special block.
    const para = [];
    while (i < lines.length && lines[i].trim() !== ""
        && !FENCE.test(lines[i]) && !/^#{1,4}\s/.test(lines[i])
        && !bullet.test(lines[i]) && !ordered.test(lines[i]) && !isTableStart(lines, i)) {
      para.push(lines[i]);
      i += 1;
    }
    blocks.push(renderParagraphLines(para, blocks.length));
  }

  return blocks;
}
