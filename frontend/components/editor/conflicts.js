// Merge conflicts in the code editor (CodeMirror 5): the blocks git leaves between
// "<<<<<<<" and ">>>>>>>" get a colour per side and, above each one, the buttons to keep
// the current side, the incoming one or both — as VS Code does. EditorPane installs this
// while the file has markers and shows the bar with the count and "next/previous".

import { t } from "../../i18n.js";

const START = /^<{7}(?: (.*))?$/;
const BASE = /^\|{7}(?: (.*))?$/; // diff3 style: the common ancestor between ours and "======="
const MID = /^={7}$/;
const END = /^>{7}(?: (.*))?$/;

export const hasConflictMarkers = (text) => /^<{7}( |$)/m.test(text ?? "");

// The conflicts of a text as line numbers: { start, base, mid, end, ours, theirs } —
// ours/theirs are the labels git wrote after the markers (HEAD, the branch).
export function findConflicts(text) {
  const lines = (text ?? "").split("\n");
  const out = [];
  let cur = null;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    let m;
    if (!cur) {
      if ((m = START.exec(line))) cur = { start: i, base: null, mid: null, end: null, ours: m[1] ?? "", theirs: "" };
    } else if (cur.mid === null && cur.base === null && BASE.test(line)) {
      cur.base = i;
    } else if (cur.mid === null && MID.test(line)) {
      cur.mid = i;
    } else if (cur.mid !== null && (m = END.exec(line))) {
      cur.end = i;
      cur.theirs = m[1] ?? "";
      out.push(cur);
      cur = null;
    } else if (START.test(line)) {
      cur = { start: i, base: null, mid: null, end: null, ours: START.exec(line)[1] ?? "", theirs: "" }; // a broken block: start over
    }
  }
  return out;
}

// The lines a conflict keeps for a choice: "ours" | "theirs" | "both".
export function resolution(lines, c, choice) {
  const ours = lines.slice(c.start + 1, (c.base ?? c.mid));
  const theirs = lines.slice(c.mid + 1, c.end);
  return choice === "ours" ? ours : choice === "theirs" ? theirs : [...ours, ...theirs];
}

export function installConflicts(cm, { onChange } = {}) {
  const CodeMirror = window.CodeMirror;
  if (!cm || !CodeMirror) return null;
  let widgets = [];
  let marked = []; // [line handle, class]
  let conflicts = [];
  let timer = null;
  let disposed = false;

  const clear = () => {
    for (const w of widgets) { try { w.clear(); } catch { /* gone */ } }
    for (const [handle, where, cls] of marked) { try { cm.removeLineClass(handle, where, cls); } catch { /* gone */ } }
    widgets = [];
    marked = [];
  };
  // "background": the colour runs under the code only, the gutter (line numbers) stays as is
  const mark = (line, cls, where = "background") => {
    const handle = cm.addLineClass(line, where, cls);
    marked.push([handle, where, cls]);
  };

  const accept = (index, choice) => {
    const c = conflicts[index];
    if (!c) return;
    const lines = cm.getValue().split("\n");
    const keep = resolution(lines, c, choice);
    const last = cm.lineCount() - 1;
    cm.operation(() => {
      if (c.end < last) {
        cm.replaceRange(keep.map((l) => `${l}\n`).join(""), { line: c.start, ch: 0 }, { line: c.end + 1, ch: 0 }, "+conflict");
      } else {
        // the block ends the file: the newline before it goes with it
        const from = c.start > 0 ? { line: c.start - 1, ch: cm.getLine(c.start - 1).length } : { line: 0, ch: 0 };
        const text = keep.length ? `${c.start > 0 ? "\n" : ""}${keep.join("\n")}` : "";
        cm.replaceRange(text, from, { line: c.end, ch: cm.getLine(c.end).length }, "+conflict");
      }
    });
    cm.focus();
  };

  const button = (label, title, cls, onClick) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = `ce-conflict-btn ${cls}`;
    b.textContent = label;
    if (title) b.title = title;
    b.addEventListener("mousedown", (e) => e.preventDefault()); // keep the editor's focus
    b.addEventListener("click", onClick);
    return b;
  };

  const scan = () => {
    if (disposed) return;
    clear();
    conflicts = findConflicts(cm.getValue());
    cm.operation(() => {
      conflicts.forEach((c, i) => {
        mark(c.start, "ce-conflict-marker");
        mark(c.start, "ce-conflict-marker-text", "text");
        for (let l = c.start + 1; l < (c.base ?? c.mid); l++) mark(l, "ce-conflict-ours");
        if (c.base !== null) {
          mark(c.base, "ce-conflict-marker");
          mark(c.base, "ce-conflict-marker-text", "text");
          for (let l = c.base + 1; l < c.mid; l++) mark(l, "ce-conflict-base");
        }
        mark(c.mid, "ce-conflict-marker");
        mark(c.mid, "ce-conflict-marker-text", "text");
        for (let l = c.mid + 1; l < c.end; l++) mark(l, "ce-conflict-theirs");
        mark(c.end, "ce-conflict-marker");
        mark(c.end, "ce-conflict-marker-text", "text");

        const el = document.createElement("div");
        el.className = "ce-conflict-actions";
        const oursName = c.ours || "HEAD";
        const theirsName = c.theirs || t("editor.conflicts.incoming");
        el.append(
          button(t("editor.conflicts.acceptOurs"), t("editor.conflicts.oursTitle", { name: oursName }), "ce-conflict-btn-ours", () => accept(i, "ours")),
          button(t("editor.conflicts.acceptTheirs"), t("editor.conflicts.theirsTitle", { name: theirsName }), "ce-conflict-btn-theirs", () => accept(i, "theirs")),
          button(t("editor.conflicts.acceptBoth"), "", "", () => accept(i, "both")),
        );
        const which = document.createElement("span");
        which.className = "ce-conflict-which";
        which.textContent = t("editor.conflicts.which", { ours: oursName, theirs: theirsName });
        el.append(which);
        widgets.push(cm.addLineWidget(c.start, el, { above: true, noHScroll: true, className: "ce-conflict-widget" }));
      });
    });
    onChange?.(conflicts.length);
  };

  const onDocChange = () => {
    clearTimeout(timer);
    timer = setTimeout(scan, 120);
  };
  cm.on("change", onDocChange);
  scan();

  const goTo = (index) => {
    const c = conflicts[index];
    if (!c) return;
    cm.setCursor({ line: c.start, ch: 0 });
    cm.scrollIntoView({ line: c.start, ch: 0 }, 80);
    cm.focus();
  };
  // the conflict after/before the cursor (wrapping around)
  const step = (dir) => {
    if (!conflicts.length) return;
    const line = cm.getCursor().line;
    let index = dir > 0 ? conflicts.findIndex((c) => c.start > line) : [...conflicts].reverse().findIndex((c) => c.start < line);
    if (dir < 0 && index !== -1) index = conflicts.length - 1 - index;
    if (index === -1) index = dir > 0 ? 0 : conflicts.length - 1;
    goTo(index);
  };

  return {
    count: () => conflicts.length,
    next: () => step(1),
    prev: () => step(-1),
    // every block, last to first so the line numbers of the earlier ones stay valid
    acceptAll: (choice) => {
      cm.operation(() => {
        for (let i = conflicts.length - 1; i >= 0; i--) accept(i, choice);
      });
      scan();
    },
    dispose: () => {
      disposed = true;
      clearTimeout(timer);
      cm.off("change", onDocChange);
      clear();
    },
  };
}
