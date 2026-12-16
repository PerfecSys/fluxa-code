// What the code editor does beyond CodeMirror's defaults, applied to every CodeMirror that
// mounts (EditorPane, per file): VS Code's keys for several cursors and line editing (the
// sublime keymap's commands do the work), code folding, the cursor's line, the spaces left at
// the end of lines, rulers, the other occurrences of what is selected — and Ctrl+F / Ctrl+H
// into the editor's own find widget instead of CodeMirror's dialog.

import { installSnippets } from "./snippets.js";

const CM = () => window.CodeMirror;

// The find widget: EditorPane registers how to open it and the widget, while it shows, how to
// move between matches (F3 / Shift+F3 and the Edit menu go through these).
let findOpener = null; // (cm, { replace }) => void
let findController = null; // { next(), prev() } | null
// → what undoes it, unless another group's pane already took its place.
export function setFindOpener(fn) {
  findOpener = fn;
  return () => { if (findOpener === fn) findOpener = null; };
}
export function setFindController(controller) { findController = controller; }

const openFind = (cm, replace) => findOpener?.(cm, { replace });
const findNext = (cm) => (findController ? findController.next() : openFind(cm, false));
const findPrev = (cm) => (findController ? findController.prev() : openFind(cm, false));

// CodeMirror's search commands (the Edit menu runs them by name) go to the widget too.
export function installFindCommands() {
  const CodeMirror = CM();
  if (!CodeMirror) return;
  Object.assign(CodeMirror.commands, {
    find: (cm) => openFind(cm, false),
    findPersistent: (cm) => openFind(cm, false),
    replace: (cm) => openFind(cm, true),
    replaceAll: (cm) => openFind(cm, true),
    findNext, findPrev,
    goToLine,
  });
}

// VS Code: Shift+Alt+↓ copies the lines of each selection below them (the cursor goes to the
// copy), Shift+Alt+↑ copies them above (the cursor stays on the top one).
function copyLines(cm, down) {
  cm.operation(() => {
    const ranges = cm.listSelections();
    const next = [];
    // bottom-up: an insertion only moves what is below it
    for (let i = ranges.length - 1; i >= 0; i--) {
      const r = ranges[i];
      const from = Math.min(r.anchor.line, r.head.line);
      const to = Math.max(r.anchor.line, r.head.line);
      const block = cm.getRange({ line: from, ch: 0 }, { line: to, ch: cm.getLine(to).length });
      cm.replaceRange(`${block}\n`, { line: from, ch: 0 }, null, "+copyLines");
      const shift = down ? to - from + 1 : 0;
      next.unshift({ anchor: { line: r.anchor.line + shift, ch: r.anchor.ch }, head: { line: r.head.line + shift, ch: r.head.ch } });
    }
    cm.setSelections(next);
  });
}

// Shift+Alt+A: a block comment around the selection, or no longer (comment addon).
function toggleBlockComment(cm) {
  const from = cm.getCursor("from");
  const to = cm.getCursor("to");
  if (!cm.uncomment(from, to, { fullLines: false })) cm.blockComment(from, to, { fullLines: false });
}

// Ctrl+G: the line to go to, asked in the editor's own small prompt (the dialog addon's box).
function goToLine(cm) {
  const current = cm.getCursor().line + 1;
  const dialog = cm.openDialog;
  if (!dialog) return;
  cm.openDialog(`<span class="ce-goto-label">Ln</span> <input type="text" class="CodeMirror-search-field" placeholder="${current} / ${cm.lineCount()}">`,
    (value) => {
      const [line, col] = String(value).split(/[:,]/).map((n) => parseInt(n, 10));
      if (!Number.isFinite(line)) return;
      cm.setCursor({ line: Math.min(Math.max(line, 1), cm.lineCount()) - 1, ch: Number.isFinite(col) ? col - 1 : 0 });
      cm.scrollIntoView(null, 100);
    }, { bottom: false, value: String(current) }); // the addon selects a value it is given: typing replaces it
}

const VS_CODE_KEYS = {
  "Ctrl-F": (cm) => openFind(cm, false),
  "Ctrl-H": (cm) => openFind(cm, true),
  F3: findNext,
  "Shift-F3": findPrev,
  "Ctrl-G": goToLine,
  // the search addon's own bindings would fight the window's (Ctrl+Shift+F is the project search)
  "Shift-Ctrl-F": false,
  "Shift-Ctrl-R": false,
  "Shift-Ctrl-G": false,
  "Alt-G": false,
  // Esc leaves the full screen (FluxaWay's editor binds "Escape", a name CodeMirror doesn't
  // give that key); otherwise Esc does what it did (one cursor again, a hint closed…)
  Esc: (cm) => (cm.getOption("fullScreen") ? cm.setOption("fullScreen", false) : CM().Pass),
  // several cursors
  "Ctrl-D": "selectNextOccurrence",
  "Shift-Ctrl-L": "selectAllOccurrences",
  "Ctrl-Alt-Up": "addCursorToPrevLine",
  "Ctrl-Alt-Down": "addCursorToNextLine",
  "Ctrl-U": "undoSelection",
  "Shift-Ctrl-U": "redoSelection",
  // lines
  "Alt-Up": "swapLineUp",
  "Alt-Down": "swapLineDown",
  "Shift-Alt-Down": (cm) => copyLines(cm, true),
  "Shift-Alt-Up": (cm) => copyLines(cm, false),
  "Shift-Ctrl-K": "deleteLine",
  "Ctrl-L": "selectLine",
  "Ctrl-]": "indentMore",
  "Ctrl-[": "indentLess",
  "Shift-Alt-A": toggleBlockComment,
  "Shift-Ctrl-\\": "goToBracket",
  // folding
  "Shift-Ctrl-[": "fold",
  "Shift-Ctrl-]": "unfold",
  "Ctrl-K Ctrl-0": "foldAll",
  "Ctrl-K Ctrl-J": "unfoldAll",
  "Ctrl-K Ctrl-L": "toggleFold",
};

// Several cursors with the mouse: Alt+click (VS Code) as well as Ctrl+click (CodeMirror);
// Shift+Alt+drag selects a column.
function configureMouse(cm, repeat, event) {
  const column = event.shiftKey && event.altKey;
  return {
    unit: column ? "rectangle" : repeat === "double" ? "word" : repeat === "triple" ? "line" : "char",
    addNew: !column && (event.ctrlKey || event.metaKey || event.altKey),
  };
}

// The editor's selectAllOccurrences: every match of the selection (or the word at the cursor).
function selectAllOccurrences(cm) {
  if (cm.somethingSelected()) {
    const commands = CM().commands;
    if (commands.findAllUnder) return commands.findAllUnder(cm);
  }
  const word = cm.findWordAt(cm.getCursor());
  cm.setSelection(word.anchor, word.head);
  CM().commands.findAllUnder?.(cm);
}

// Applies the features to `cm` for the given settings; the returned function undoes them.
// rulers: [column…]; activeLine, trailingSpace: booleans; language: the file's mode (for the
// snippets' catalog; the editor's mode option when absent).
export function enhanceCodeMirror(cm, { rulers = [], activeLine = true, trailingSpace = true, language } = {}) {
  const CodeMirror = CM();
  if (!CodeMirror) return () => {};
  const commands = CodeMirror.commands;
  if (!commands.selectAllOccurrences) commands.selectAllOccurrences = selectAllOccurrences;
  const has = (option) => option in CodeMirror.defaults; // the addon is loaded
  const previous = {};
  const set = (option, value) => {
    if (!(option in previous)) previous[option] = cm.getOption(option);
    cm.setOption(option, value);
  };

  if (has("foldGutter")) {
    const gutters = (cm.getOption("gutters") ?? []).filter((g) => g !== "CodeMirror-foldgutter");
    const lint = gutters.indexOf("CodeMirror-lint-markers");
    // the fold arrows next to the code (after the numbers and the lint marks), as VS Code
    set("gutters", lint === -1 ? [...gutters, "CodeMirror-foldgutter"] : [...gutters.slice(0, lint + 1), "CodeMirror-foldgutter", ...gutters.slice(lint + 1)]);
    set("foldGutter", true);
    set("foldOptions", { widget: "⋯" });
  }
  if (has("styleActiveLine")) set("styleActiveLine", !!activeLine);
  if (has("showTrailingSpace")) set("showTrailingSpace", !!trailingSpace);
  if (has("rulers")) set("rulers", rulers.filter((c) => c > 0).map((column) => ({ column, className: "ce-ruler" })));
  if (has("highlightSelectionMatches")) set("highlightSelectionMatches", { minChars: 2, showToken: /[\w$]/, annotateScrollbar: false, trim: true, delay: 150 });
  // "doisdois" with Ctrl+Shift+L: two selections side by side stay two (CodeMirror joins the
  // ones that touch), and typing X gives XX
  set("selectionsMayTouch", true);
  set("configureMouse", configureMouse);
  set("extraKeys", { ...(cm.getOption("extraKeys") ?? {}), ...VS_CODE_KEYS });
  // snippets by Tab (snippets.js); before the options go back, since it wraps hintOptions
  const undoSnippets = installSnippets(cm, { language });

  return () => {
    undoSnippets();
    for (const [option, value] of Object.entries(previous)) {
      try { cm.setOption(option, value); } catch { /* the editor is gone */ }
    }
  };
}
