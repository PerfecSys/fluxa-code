// The window's keyboard shortcuts: each command of the palette (by id) has a default key;
// Settings → Shortcuts (config.keybindings: id → chord, "" = none) overrides them. A chord
// is written "Ctrl+Shift+P": the modifiers in that order, then the key (a letter in upper
// case, "F5", "ArrowRight", "`", "\\", ","…). The code editor's own keys (CodeMirror:
// Ctrl+D, Alt+↑…) are not here.

export const DEFAULT_KEYS = {
  "goto-file": "Ctrl+P",
  "command-palette": "Ctrl+Shift+P",
  "search-project": "Ctrl+Shift+F",
  "git-panel": "Ctrl+Shift+G",
  "goto-symbol": "Ctrl+Shift+O",
  "new-file": "Ctrl+Alt+N",
  "new-folder": "",
  "print": "Ctrl+Alt+P",
  "format": "Shift+Alt+F",
  "save": "Ctrl+S",
  "save-all": "Ctrl+Alt+S",
  "close-tab": "Alt+W",
  "next-tab": "Ctrl+Alt+ArrowRight",
  "prev-tab": "Ctrl+Alt+ArrowLeft",
  "split": "Ctrl+\\",
  "close-group": "",
  "terminal": "Ctrl+`",
  "new-terminal": "Ctrl+Shift+`",
  "assistant": "Ctrl+Alt+B", // VS Code's for the secondary side bar, where its chat is
  "run-file": "F5",
  "refresh": "",
  "settings": "Ctrl+,",
  "extensions": "",
  "git-blame": "",
  "git-clone": "",
  "about": "",
};

const MODIFIERS = new Set(["Control", "Shift", "Alt", "Meta", "AltGraph", "CapsLock", "NumLock", "OS"]);

// The chord of a keyboard event, or null for a modifier alone. Letters come out in upper
// case whatever Shift does to them; a space is "Space".
export function chordOf(e) {
  if (!e.key || MODIFIERS.has(e.key)) return null;
  const parts = [];
  if (e.ctrlKey) parts.push("Ctrl");
  if (e.shiftKey) parts.push("Shift");
  if (e.altKey) parts.push("Alt");
  if (e.metaKey) parts.push("Meta");
  let key = e.key;
  if (key === " ") key = "Space";
  else if (key.length === 1) key = key.toUpperCase();
  // Shift with a digit or a symbol comes as the shifted character; the code says which key
  if (e.shiftKey && /^Digit\d$/.test(e.code ?? "")) key = e.code.slice(5);
  parts.push(key);
  return parts.join("+");
}

// A chord the user may bind: a modifier (not Shift alone) or a function key, so plain
// typing never triggers a command.
export function isBindable(chord) {
  if (!chord) return false;
  const key = chord.split("+").pop();
  return /^F\d{1,2}$/.test(key) || /(^|\+)(Ctrl|Alt|Meta)\+/.test(chord) || chord.startsWith("Ctrl") || chord.startsWith("Alt") || chord.startsWith("Meta");
}

// { byId: id → chord ("" = none), byChord: chord → id } with the user's choices over the defaults.
export function resolveBindings(custom) {
  const byId = { ...DEFAULT_KEYS };
  for (const [id, chord] of Object.entries(custom ?? {})) {
    if (id in byId && typeof chord === "string") byId[id] = chord;
  }
  const byChord = {};
  for (const [id, chord] of Object.entries(byId)) if (chord) byChord[chord] = id;
  return { byId, byChord };
}

// The chord as the interface shows it ("Ctrl+ArrowRight" → "Ctrl+→").
export function keyLabel(chord) {
  return (chord ?? "").replace("ArrowRight", "→").replace("ArrowLeft", "←").replace("ArrowUp", "↑").replace("ArrowDown", "↓");
}
