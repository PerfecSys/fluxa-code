// Find and replace in the open file (Ctrl+F / Ctrl+H), as VS Code's box at the top right of
// the editor: the text, Aa / .* / ab| toggles (Alt+C, Alt+R, Alt+W), "n de m", previous / next
// (Shift+Enter / Enter, F3), replace one or all. Every match is highlighted in the text and
// marked on the scrollbar; the current one is the selection. The last search comes back when
// the box opens again.

import { h, useState, useEffect, useRef, useCallback, useI18n } from "/dist/fluxaway.js";
import { setFindController } from "./codeEditing.js";

const CM = () => window.CodeMirror;

const last = { query: "", replacement: "", caseSensitive: false, regex: false, wholeWord: false };
const MAX_MATCHES = 20000;

const escapeRegex = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

// The RegExp of a search ("invalid" when the expression doesn't compile), or null for nothing.
function buildQuery(text, { caseSensitive, regex, wholeWord }) {
  if (!text) return null;
  let source = regex ? text : escapeRegex(text);
  if (wholeWord) source = `(?<![\\p{L}\\p{N}_])(?:${source})(?![\\p{L}\\p{N}_])`;
  try {
    return new RegExp(source, `gu${caseSensitive ? "" : "i"}`);
  } catch {
    return "invalid";
  }
}

const samePos = (a, b) => a.line === b.line && a.ch === b.ch;

function allMatches(cm, re) {
  const out = [];
  const cursor = cm.getSearchCursor(re, { line: 0, ch: 0 });
  while (out.length < MAX_MATCHES && cursor.findNext()) out.push({ from: cursor.from(), to: cursor.to() });
  return out;
}

// A one-line highlighter of the matches (CodeMirror overlays run per line).
function overlayFor(re) {
  const lineRe = new RegExp(re.source, re.flags.replace("g", "") + "g");
  return {
    token(stream) {
      lineRe.lastIndex = stream.pos;
      const m = lineRe.exec(stream.string);
      if (m && m.index === stream.pos) {
        stream.pos += m[0].length || 1;
        return "ce-find-match";
      }
      if (m) stream.pos = m.index;
      else stream.skipToEnd();
      return null;
    },
  };
}

// getCM(): the file's CodeMirror now (it is another one after a tab switch). mode: { replace,
// tick } — tick changes when the box is asked for again (focus the text, take the selection).
export function FindWidget({ getCM, mode, editorKey, onClose }) {
  const { t } = useI18n();
  const [query, setQuery] = useState(last.query);
  const [replacement, setReplacement] = useState(last.replacement);
  const [caseSensitive, setCaseSensitive] = useState(last.caseSensitive);
  const [regex, setRegex] = useState(last.regex);
  const [wholeWord, setWholeWord] = useState(last.wholeWord);
  const [showReplace, setShowReplace] = useState(!!mode.replace);
  const [count, setCount] = useState({ total: 0, index: 0, invalid: false });
  const inputRef = useRef(null);
  const marks = useRef({ overlay: null, scrollbar: null, cm: null });

  Object.assign(last, { query, replacement, caseSensitive, regex, wholeWord });
  const re = buildQuery(query, { caseSensitive, regex, wholeWord });
  const valid = re && re !== "invalid" ? re : null;

  // The box opens (or is asked for again): the selection becomes the text, which gets the focus.
  useEffect(() => {
    const cm = getCM();
    if (cm?.somethingSelected()) {
      const selected = cm.getSelection();
      if (!selected.includes("\n")) setQuery(selected);
    }
    if (mode.replace) setShowReplace(true);
    queueMicrotask(() => { inputRef.current?.focus(); inputRef.current?.select(); });
  }, [mode.tick]);

  const clearMarks = () => {
    const { overlay, scrollbar, cm } = marks.current;
    if (cm && overlay) { try { cm.removeOverlay(overlay); } catch { /* gone */ } }
    try { scrollbar?.clear(); } catch { /* gone */ }
    marks.current = { overlay: null, scrollbar: null, cm: null };
  };

  // Where the current match stands among all of them (0 when the selection isn't a match).
  const locate = useCallback((cm, matches) => {
    const from = cm.getCursor("from");
    const to = cm.getCursor("to");
    const at = matches.findIndex((m) => samePos(m.from, from) && samePos(m.to, to));
    return at + 1;
  }, []);

  const refresh = useCallback(() => {
    const cm = getCM();
    clearMarks();
    if (!cm || !valid) {
      setCount({ total: 0, index: 0, invalid: re === "invalid" });
      return [];
    }
    const matches = allMatches(cm, valid);
    const overlay = overlayFor(valid);
    cm.addOverlay(overlay);
    let scrollbar = null;
    if (cm.showMatchesOnScrollbar && matches.length) {
      try { scrollbar = cm.showMatchesOnScrollbar(valid, false, { className: "ce-find-scrollbar" }); } catch { scrollbar = null; }
    }
    marks.current = { overlay, scrollbar, cm };
    setCount({ total: matches.length, index: locate(cm, matches), invalid: false });
    return matches;
  }, [getCM, valid?.source, valid?.flags, re === "invalid", locate]);

  // Select a match: the first one at/after the cursor (the search as typed), the next or the
  // previous one, wrapping around the file.
  const select = useCallback((direction) => {
    const cm = getCM();
    if (!cm || !valid) return;
    const Pos = CM().Pos;
    let cursor;
    if (direction === "prev") {
      cursor = cm.getSearchCursor(valid, cm.getCursor("from"));
      if (!cursor.findPrevious()) {
        cursor = cm.getSearchCursor(valid, Pos(cm.lastLine(), cm.getLine(cm.lastLine()).length));
        if (!cursor.findPrevious()) return;
      }
    } else {
      cursor = cm.getSearchCursor(valid, direction === "next" ? cm.getCursor("to") : cm.getCursor("from"));
      if (!cursor.findNext()) {
        cursor = cm.getSearchCursor(valid, Pos(0, 0));
        if (!cursor.findNext()) return;
      }
    }
    cm.setSelection(cursor.from(), cursor.to());
    cm.scrollIntoView({ from: cursor.from(), to: cursor.to() }, 80);
    setCount((c) => ({ ...c, index: locate(cm, allMatches(cm, valid)) }));
  }, [getCM, valid?.source, valid?.flags, locate]);

  // The text or an option changed, or the file: mark the matches and stand on the first one
  // from the cursor on.
  useEffect(() => {
    const matches = refresh();
    if (matches.length) select("here");
  }, [refresh, editorKey]);

  // The file is edited: the marks follow the text (overlays do), the count doesn't — redo it.
  useEffect(() => {
    const cm = getCM();
    if (!cm) return;
    let timer = null;
    const onChange = () => { clearTimeout(timer); timer = setTimeout(() => refresh(), 150); };
    cm.on("change", onChange);
    return () => { clearTimeout(timer); cm.off("change", onChange); };
  }, [getCM, refresh, editorKey]);

  // F3 / Shift+F3 and the Edit menu reach the box while it shows.
  useEffect(() => {
    setFindController({ next: () => select("next"), prev: () => select("prev") });
    return () => setFindController(null);
  }, [select]);

  useEffect(() => () => clearMarks(), []);

  const close = () => {
    clearMarks();
    onClose();
    getCM()?.focus();
  };

  const expand = (matched) => (regex ? matched.replace(new RegExp(valid.source, valid.flags.replace("g", "")), replacement) : replacement);

  const replaceOne = () => {
    const cm = getCM();
    if (!cm || !valid) return;
    const selected = cm.getSelection();
    const whole = new RegExp(`^(?:${valid.source})$`, valid.flags.replace("g", ""));
    if (cm.somethingSelected() && whole.test(selected)) cm.replaceSelection(expand(selected), "around");
    select("next");
    refresh();
  };

  const replaceAll = () => {
    const cm = getCM();
    if (!cm || !valid) return;
    cm.operation(() => {
      const cursor = cm.getSearchCursor(valid, { line: 0, ch: 0 });
      let n = 0;
      while (n++ < MAX_MATCHES && cursor.findNext()) cursor.replace(expand(cm.getRange(cursor.from(), cursor.to())));
    });
    refresh();
  };

  // The box's keys stop here: the window's own (Alt+W closes the tab) must not see them.
  const onKey = (e) => {
    const handled = () => { e.preventDefault(); e.stopPropagation(); };
    if (e.key === "Escape") { handled(); close(); return; }
    if (e.altKey && !e.ctrlKey) {
      const key = e.key.toLowerCase();
      if (key === "c") { handled(); setCaseSensitive((v) => !v); return; }
      if (key === "r") { handled(); setRegex((v) => !v); return; }
      if (key === "w") { handled(); setWholeWord((v) => !v); return; }
    }
    if (e.key === "Enter") {
      handled();
      if (e.ctrlKey && e.altKey) replaceAll();
      else if (e.target.dataset.role === "replace") replaceOne();
      else select(e.shiftKey ? "prev" : "next");
      return;
    }
    if (e.key === "F3") { handled(); select(e.shiftKey ? "prev" : "next"); return; }
    // Ctrl+F / Ctrl+H in the box: keep it (and show Replace), nothing else
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && (e.key === "f" || e.key === "h")) {
      handled();
      if (e.key === "h") setShowReplace(true);
      inputRef.current?.select();
    }
  };

  // The buttons keep the keyboard in the box: a click runs the action and the text gets the focus back.
  const toggle = (key, active, title, label, onClick) => h("button", {
    key, type: "button", className: `ce-find-toggle${active ? " is-active" : ""}`, title, tabIndex: -1,
    onClick: () => { onClick(); inputRef.current?.focus(); },
  }, label);
  const action = (key, icon, title, onClick, disabled = false) => h("button", {
    key, type: "button", className: "ce-find-action", title, disabled, tabIndex: -1,
    onClick: () => { onClick(); if (key !== "close") inputRef.current?.focus(); },
  }, h("i", { className: `bi bi-${icon}` }));

  const status = count.invalid ? t("editor.find.invalidRegex")
    : !query ? "" : count.total === 0 ? t("editor.find.noResults")
      : count.index ? t("editor.find.ofTotal", { index: count.index, total: count.total }) : t("editor.find.total", { count: count.total });

  return h("div", { className: `ce-find${showReplace ? " ce-find-with-replace" : ""}`, onKeyDown: onKey, role: "search" },
    h("button", {
      type: "button", className: `ce-find-expander${showReplace ? " is-open" : ""}`, title: t("editor.find.toggleReplace"),
      onClick: () => setShowReplace((v) => !v), tabIndex: -1,
    }, h("i", { className: `bi bi-chevron-${showReplace ? "down" : "right"}` })),
    h("div", { className: "ce-find-rows" },
      h("div", { key: "find", className: "ce-find-row" },
        h("div", { key: "field", className: `ce-find-field${count.invalid || (query && !count.total) ? " is-empty" : ""}` },
          h("input", {
            ref: inputRef, type: "text", value: query, placeholder: t("editor.find.placeholder"), spellcheck: "false",
            onInput: (e) => setQuery(e.target.value),
          }),
          toggle("case", caseSensitive, t("editor.find.matchCase"), "Aa", () => setCaseSensitive((v) => !v)),
          toggle("word", wholeWord, t("editor.find.wholeWord"), h("span", { className: "ce-find-ab" }, "ab"), () => setWholeWord((v) => !v)),
          toggle("regex", regex, t("editor.find.regex"), ".*", () => setRegex((v) => !v)),
        ),
        h("span", { key: "count", className: `ce-find-count${query && (count.invalid || !count.total) ? " is-empty" : ""}` }, status),
        action("prev", "arrow-up", t("editor.find.previous"), () => select("prev"), !count.total),
        action("next", "arrow-down", t("editor.find.next"), () => select("next"), !count.total),
        action("close", "x-lg", t("editor.find.close"), close),
      ),
      showReplace && h("div", { key: "replace", className: "ce-find-row" },
        h("div", { key: "field", className: "ce-find-field" },
          h("input", {
            type: "text", value: replacement, placeholder: t("editor.find.replacePlaceholder"), spellcheck: "false",
            dataset: { role: "replace" },
            onInput: (e) => setReplacement(e.target.value),
          }),
        ),
        action("one", "arrow-right-circle", t("editor.find.replaceOne"), replaceOne, !count.total),
        action("all", "check2-all", t("editor.find.replaceAll"), replaceAll, !count.total),
      ),
    ),
  );
}
