// Snippets expanded by Tab, as VS Code's: a word before the cursor that is a prefix for the
// editor's language (`def` in Python, `for` in JavaScript…) becomes its body, with the tab
// stops as text markers; Tab selects the next one, Shift+Tab the previous, Escape (or the cursor
// leaving the stops) ends the session. The autocomplete list (Ctrl+Space) shows the prefixes too.
//
// Template syntax: `${1:placeholder}`, `${2}`, `$3`, `$0` where the cursor ends (added at the end
// of the body when absent); a tab character is one indent unit (spaces, as the editor indents);
// lines after the first get the indentation of the line the snippet expands on; `\$` is a `$`.
// Stops with the same number (`${1:i}` three times in a `for`) edit together: typing in the one
// with the cursor is copied to the others.

const CM = () => window.CodeMirror;

const s = (prefix, description, body) => ({ prefix, description, body });

const JAVASCRIPT = [
  s("fn", "function", "function ${1:name}(${2:args}) {\n\t$0\n}"),
  s("afn", "async function", "async function ${1:name}(${2:args}) {\n\t$0\n}"),
  s("arrow", "arrow function", "(${1:args}) => {\n\t$0\n}"),
  s("cls", "class", "class ${1:Name} {\n\tconstructor(${2:args}) {\n\t\t$0\n\t}\n}"),
  s("for", "for loop", "for (let ${1:i} = 0; ${1:i} < ${2:array}.length; ${1:i}++) {\n\t$0\n}"),
  s("forof", "for…of loop", "for (const ${1:item} of ${2:iterable}) {\n\t$0\n}"),
  s("if", "if", "if (${1:condition}) {\n\t$0\n}"),
  s("ife", "if…else", "if (${1:condition}) {\n\t$2\n} else {\n\t$0\n}"),
  s("try", "try…catch", "try {\n\t$1\n} catch (${2:err}) {\n\t$0\n}"),
  s("log", "console.log", "console.log($1);$0"),
  s("imp", "import", "import ${1:name} from \"${2:module}\";$0"),
  s("exp", "export function", "export function ${1:name}(${2:args}) {\n\t$0\n}"),
  s("expd", "export default", "export default $0"),
];

// Catalog per CodeMirror mode name (see catalogKey for how a MIME or a mode spec gets here).
export const SNIPPETS = {
  python: [
    s("def", "function", "def ${1:name}(${2:args}):\n\t${0:pass}"),
    s("class", "class", "class ${1:Name}:\n\tdef __init__(self${2:, args}):\n\t\t${0:pass}"),
    s("if", "if", "if ${1:condition}:\n\t${0:pass}"),
    s("elif", "elif", "elif ${1:condition}:\n\t${0:pass}"),
    s("else", "else", "else:\n\t${0:pass}"),
    s("for", "for loop", "for ${1:item} in ${2:iterable}:\n\t${0:pass}"),
    s("while", "while loop", "while ${1:condition}:\n\t${0:pass}"),
    s("try", "try…except", "try:\n\t${1:pass}\nexcept ${2:Exception} as ${3:e}:\n\t${0:pass}"),
    s("with", "with", "with ${1:expression} as ${2:name}:\n\t${0:pass}"),
    s("main", "if __name__ == \"__main__\"", "if __name__ == \"__main__\":\n\t${0:main()}"),
  ],
  javascript: JAVASCRIPT,
  typescript: [
    ...JAVASCRIPT,
    s("iface", "interface", "interface ${1:Name} {\n\t$0\n}"),
    s("type", "type alias", "type ${1:Name} = $0;"),
  ],
  htmlmixed: [
    s("html5", "HTML5 document", "<!DOCTYPE html>\n<html lang=\"${1:en}\">\n<head>\n\t<meta charset=\"UTF-8\">\n\t<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">\n\t<title>${2:Document}</title>\n</head>\n<body>\n\t$0\n</body>\n</html>"),
    s("div", "div", "<div class=\"${1:name}\">\n\t$0\n</div>"),
    s("a", "link", "<a href=\"${1:#}\">${0:text}</a>"),
    s("img", "image", "<img src=\"${1:image.png}\" alt=\"${2:description}\">$0"),
    s("form", "form", "<form action=\"${1:#}\" method=\"${2:post}\">\n\t$0\n</form>"),
    s("input", "input", "<input type=\"${1:text}\" name=\"${2:name}\" id=\"${3:id}\">$0"),
    s("script", "script", "<script>\n\t$0\n</script>"),
    s("scriptsrc", "external script", "<script src=\"${1:script.js}\"></script>$0"),
    s("style", "style", "<style>\n\t$0\n</style>"),
    s("link", "stylesheet", "<link rel=\"stylesheet\" href=\"${1:style.css}\">$0"),
  ],
  css: [
    s("media", "media query", "@media (${1:max-width: 768px}) {\n\t$0\n}"),
    s("flex", "flexbox", "display: flex;\nalign-items: ${1:center};\njustify-content: ${2:space-between};$0"),
    s("grid", "grid", "display: grid;\ngrid-template-columns: ${1:repeat(3, 1fr)};\ngap: ${2:1rem};$0"),
    s("kf", "keyframes", "@keyframes ${1:name} {\n\tfrom {\n\t\t$2\n\t}\n\tto {\n\t\t$0\n\t}\n}"),
  ],
  sql: [
    s("sel", "SELECT", "SELECT ${1:*}\nFROM ${2:table};$0"),
    s("selw", "SELECT … WHERE", "SELECT ${1:*}\nFROM ${2:table}\nWHERE ${3:condition};$0"),
    s("ins", "INSERT", "INSERT INTO ${1:table} (${2:columns})\nVALUES (${3:values});$0"),
    s("upd", "UPDATE", "UPDATE ${1:table}\nSET ${2:column = value}\nWHERE ${3:condition};$0"),
    s("del", "DELETE", "DELETE FROM ${1:table}\nWHERE ${2:condition};$0"),
    s("cte", "WITH (CTE)", "WITH ${1:name} AS (\n\t${2:SELECT 1}\n)\nSELECT ${3:*}\nFROM ${1:name};$0"),
    s("join", "JOIN", "${1:INNER} JOIN ${2:table} ON ${3:condition}$0"),
  ],
  shell: [
    s("if", "if", "if [ ${1:condition} ]; then\n\t$0\nfi"),
    s("for", "for loop", "for ${1:item} in ${2:list}; do\n\t$0\ndone"),
    s("while", "while loop", "while ${1:condition}; do\n\t$0\ndone"),
    s("fn", "function", "${1:name}() {\n\t$0\n}"),
    s("case", "case", "case ${1:\\$var} in\n\t${2:pattern})\n\t\t$3\n\t\t;;\n\t*)\n\t\t$0\n\t\t;;\nesac"),
  ],
  go: [
    s("fn", "function", "func ${1:name}(${2:args}) ${3:error} {\n\t$0\n}"),
    s("main", "func main", "func main() {\n\t$0\n}"),
    s("if", "if", "if ${1:condition} {\n\t$0\n}"),
    s("for", "for loop", "for ${1:i} := 0; ${1:i} < ${2:n}; ${1:i}++ {\n\t$0\n}"),
    s("forr", "for range", "for ${1:_}, ${2:v} := range ${3:items} {\n\t$0\n}"),
    s("struct", "struct", "type ${1:Name} struct {\n\t$0\n}"),
    s("err", "if err != nil", "if err != nil {\n\t${0:return err}\n}"),
  ],
  rust: [
    s("fn", "function", "fn ${1:name}(${2:args}) {\n\t$0\n}"),
    s("main", "fn main", "fn main() {\n\t$0\n}"),
    s("struct", "struct", "struct ${1:Name} {\n\t$0\n}"),
    s("impl", "impl", "impl ${1:Name} {\n\t$0\n}"),
    s("match", "match", "match ${1:expr} {\n\t${2:pattern} => ${3:value},\n\t_ => ${0:()},\n}"),
    s("if", "if", "if ${1:condition} {\n\t$0\n}"),
    s("for", "for loop", "for ${1:item} in ${2:iter} {\n\t$0\n}"),
  ],
};

// SQL keywords are typed in either case; the other languages' prefixes are exact.
const IGNORE_CASE = new Set(["sql"]);

// The catalog key for a mode option: a name ("python"), a MIME ("text/typescript",
// "text/x-go"…) or a spec ({ name: "javascript", typescript: true }); null when no catalog.
export function catalogKey(mode) {
  if (!mode) return null;
  let spec = mode;
  try { spec = CM()?.resolveMode?.(mode) ?? mode; } catch { /* keep the raw value */ }
  const name = typeof spec === "string" ? spec : spec?.name;
  if (!name) return null;
  if (name === "javascript") {
    if (spec.json) return null;
    return spec.typescript ? "typescript" : "javascript";
  }
  if (name === "typescript" || name === "text/typescript") return "typescript";
  return name in SNIPPETS ? name : null;
}

export function snippetsForMode(mode) {
  const key = catalogKey(mode);
  return key ? SNIPPETS[key] : [];
}

// --- templates ----------------------------------------------------------------------------

// `${1:placeholder}`, `${2}`, `$3` and `\$` → [{ text } | { index, placeholder }]
const TEMPLATE_RE = /\\\$|\$(\d+)|\$\{(\d+)(?::((?:[^}\\]|\\.)*))?\}/g;

function parseTemplate(body) {
  const parts = [];
  let last = 0;
  let m;
  TEMPLATE_RE.lastIndex = 0;
  while ((m = TEMPLATE_RE.exec(body))) {
    if (m.index > last) parts.push({ text: body.slice(last, m.index) });
    if (m[0] === "\\$") parts.push({ text: "$" });
    else parts.push({ index: parseInt(m[1] ?? m[2], 10), placeholder: (m[3] ?? "").replace(/\\(.)/g, "$1") });
    last = m.index + m[0].length;
  }
  if (last < body.length) parts.push({ text: body.slice(last) });
  return parts;
}

const parsed = (snippet) => (snippet.parts ??= parseTemplate(snippet.body));

// The text to insert at `from` and where each stop lands, for this editor's indentation.
function renderSnippet(cm, snippet, from) {
  const unit = cm.getOption("indentWithTabs") ? "\t" : " ".repeat(cm.getOption("indentUnit") || 4);
  const indent = (cm.getLine(from.line) ?? "").match(/^[ \t]*/)[0];
  let text = "";
  let line = from.line;
  let ch = from.ch;
  const append = (str) => {
    for (const c of str) {
      if (c === "\n") { text += `\n${indent}`; line++; ch = indent.length; }
      else if (c === "\t") { text += unit; ch += unit.length; }
      else { text += c; ch++; }
    }
  };
  const fields = [];
  for (const part of parsed(snippet)) {
    if (part.text != null) { append(part.text); continue; }
    const start = { line, ch };
    append(part.placeholder);
    fields.push({ index: part.index, from: start, to: { line, ch } });
  }
  if (!fields.some((f) => f.index === 0)) fields.push({ index: 0, from: { line, ch }, to: { line, ch } });
  return { text, fields };
}

// --- sessions -----------------------------------------------------------------------------

const cmp = (a, b) => a.line - b.line || a.ch - b.ch;
const contains = (range, pos) => cmp(range.from, pos) <= 0 && cmp(pos, range.to) <= 0;
const MARK_OPTIONS = { className: "ce-snippet-field", inclusiveLeft: true, inclusiveRight: true, clearWhenEmpty: false };

const session = (cm) => cm.state.ceSnippet ?? null;
const rangesOf = (stop) => stop.marks.map((m) => m.find()).filter(Boolean);

function endSession(cm) {
  const current = session(cm);
  if (!current) return;
  cm.state.ceSnippet = null;
  cm.off("cursorActivity", onCursorActivity);
  cm.off("changes", onChanges);
  for (const stop of current.stops) for (const mark of stop.marks) mark.clear();
}

function startSession(cm, fields) {
  endSession(cm);
  const groups = new Map();
  for (const f of fields) (groups.get(f.index) ?? groups.set(f.index, []).get(f.index)).push(f);
  const order = [...groups.keys()].filter((i) => i !== 0).sort((a, b) => a - b);
  order.push(0); // renderSnippet guarantees a final stop
  const stops = order.map((index) => ({ index, marks: groups.get(index).map((f) => cm.markText(f.from, f.to, MARK_OPTIONS)) }));
  cm.state.ceSnippet = { stops, current: -1, mirroring: false };
  cm.on("cursorActivity", onCursorActivity);
  cm.on("changes", onChanges);
  selectStop(cm, 0);
}

// Selects the stop's text (the first of its markers); the final stop ends the session.
function selectStop(cm, i) {
  const current = session(cm);
  const stop = current.stops[i];
  const range = rangesOf(stop)[0];
  current.current = i;
  if (range) cm.setSelection(range.from, range.to);
  if (stop.index === 0) endSession(cm);
}

function moveStop(cm, dir) {
  const current = session(cm);
  if (!current) return;
  let i = current.current + dir;
  while (i >= 0 && i < current.stops.length && !rangesOf(current.stops[i]).length) i += dir;
  if (i < 0) i = current.current; // Shift+Tab on the first stop stays there
  if (i >= current.stops.length) { endSession(cm); return; }
  selectStop(cm, i);
}

// The cursor outside every stop ends the session; inside another stop makes that the current one.
function onCursorActivity(cm) {
  const current = session(cm);
  if (!current || current.mirroring) return;
  const selections = cm.listSelections();
  if (selections.length !== 1) { endSession(cm); return; }
  const { anchor, head } = selections[0];
  const inside = (stop) => rangesOf(stop).some((r) => contains(r, head) && contains(r, anchor));
  if (inside(current.stops[current.current])) return;
  const other = current.stops.findIndex((stop, i) => i !== current.current && stop.index !== 0 && inside(stop));
  if (other !== -1) { current.current = other; return; }
  endSession(cm);
}

// Stops with the same number: what is typed in the one with the cursor goes to the others.
function onChanges(cm, changes) {
  const current = session(cm);
  if (!current || current.mirroring) return;
  if (changes.every((c) => c.origin === "undo" || c.origin === "redo")) return;
  const stop = current.stops[current.current];
  if (!stop || stop.marks.length < 2) return;
  const head = cm.getCursor("head");
  const source = stop.marks.find((m) => { const r = m.find(); return r && contains(r, head); });
  if (!source) return;
  const sourceRange = source.find();
  const text = cm.getRange(sourceRange.from, sourceRange.to);
  const origin = changes[changes.length - 1]?.origin ?? "+input"; // merges with the typing in the history
  current.mirroring = true;
  try {
    cm.operation(() => {
      for (const mark of stop.marks) {
        if (mark === source) continue;
        const r = mark.find();
        if (r && cm.getRange(r.from, r.to) !== text) cm.replaceRange(text, r.from, r.to, origin);
      }
    });
  } finally {
    current.mirroring = false;
  }
}

// Replaces [from, to) with the snippet's body and starts its session.
export function expandSnippet(cm, snippet, from, to) {
  const { text, fields } = renderSnippet(cm, snippet, from);
  cm.operation(() => {
    cm.replaceRange(text, from, to, "+snippet");
    startSession(cm, fields);
  });
}

// --- matching -----------------------------------------------------------------------------

const wordBefore = (cm, pos) => (cm.getLine(pos.line) ?? "").slice(0, pos.ch).match(/\w+$/)?.[0] ?? "";

// The snippet whose prefix is the word just before the cursor, with the word's range.
function snippetAtCursor(cm, catalog, key) {
  const cursor = cm.getCursor();
  const word = wordBefore(cm, cursor);
  if (!word) return null;
  const ignoreCase = IGNORE_CASE.has(key);
  const snippet = catalog.find((sn) => (ignoreCase ? sn.prefix.toLowerCase() === word.toLowerCase() : sn.prefix === word));
  return snippet ? { snippet, from: { line: cursor.line, ch: cursor.ch - word.length }, to: cursor } : null;
}

// The hint-list entries for the prefixes that start with the word before the cursor, split
// into the ones the word matches exactly (they go first in the list, so that Tab — which
// picks the active hint while the list shows — expands the snippet) and the rest.
function hintEntries(cm, catalog) {
  const cursor = cm.getCursor();
  const word = wordBefore(cm, cursor).toLowerCase();
  const entry = (sn) => ({
    text: sn.prefix,
    displayText: `${sn.prefix} ⇥ ${sn.description}`,
    className: "ce-snippet-hint",
    snippet: sn,
    hint: (editor, _data, item) => {
      const at = editor.getCursor();
      const typed = wordBefore(editor, at);
      expandSnippet(editor, item.snippet, { line: at.line, ch: at.ch - typed.length }, at);
    },
  });
  const matching = catalog.filter((sn) => sn.prefix.toLowerCase().startsWith(word));
  return {
    exact: matching.filter((sn) => sn.prefix.toLowerCase() === word).map(entry),
    partial: matching.filter((sn) => sn.prefix.toLowerCase() !== word).map(entry),
  };
}

// --- installation -------------------------------------------------------------------------

// Snippets for one editor: Tab / Shift+Tab / Escape (before the editor's own extraKeys, which
// still get the key when no snippet applies) and the prefixes in the autocomplete list.
// `language`: the mode to take the catalog from; the editor's mode option when absent.
// The returned function undoes everything.
export function installSnippets(cm, { language } = {}) {
  const CodeMirror = CM();
  if (!CodeMirror) return () => {};
  const resolve = () => {
    const key = catalogKey(language) ?? catalogKey(cm.getOption("mode"));
    return { key, catalog: key ? SNIPPETS[key] : [] };
  };

  const keyMap = {
    Tab: (editor) => {
      const current = session(editor);
      if (editor.listSelections().length !== 1) return CodeMirror.Pass;
      if (current && editor.somethingSelected()) { moveStop(editor, 1); return undefined; }
      if (!editor.somethingSelected()) {
        const { key, catalog } = resolve();
        const match = catalog.length ? snippetAtCursor(editor, catalog, key) : null;
        if (match) { expandSnippet(editor, match.snippet, match.from, match.to); return undefined; }
      }
      if (current) { moveStop(editor, 1); return undefined; }
      return CodeMirror.Pass;
    },
    "Shift-Tab": (editor) => {
      if (!session(editor)) return CodeMirror.Pass;
      moveStop(editor, -1);
      return undefined;
    },
    Esc: (editor) => {
      if (!session(editor)) return CodeMirror.Pass;
      endSession(editor);
      return undefined;
    },
  };
  cm.addKeyMap(keyMap);

  // the hint list: the editor's own entries (FullCodeEditor's genericHint) plus the prefixes
  let previousHintOptions;
  if ("hintOptions" in CodeMirror.defaults) {
    previousHintOptions = cm.getOption("hintOptions");
    const original = previousHintOptions?.hint ?? CodeMirror.hint?.auto ?? null;
    const merge = (editor, result) => {
      const { exact, partial } = hintEntries(editor, resolve().catalog);
      if (!exact.length && !partial.length) return result;
      if (!result) {
        const cursor = editor.getCursor();
        const word = wordBefore(editor, cursor);
        return { list: [...exact, ...partial], from: { line: cursor.line, ch: cursor.ch - word.length }, to: cursor };
      }
      return { ...result, list: [...exact, ...result.list, ...partial] };
    };
    let hint;
    if (original?.async) {
      hint = (editor, callback, options) => original(editor, (result) => callback(merge(editor, result)), options);
      hint.async = true;
    } else {
      hint = (editor, options) => {
        const result = original ? original(editor, options) : null;
        return result && typeof result.then === "function" ? result.then((r) => merge(editor, r)) : merge(editor, result);
      };
    }
    cm.setOption("hintOptions", { ...(previousHintOptions ?? {}), hint });
  }

  return () => {
    endSession(cm);
    cm.removeKeyMap(keyMap);
    if (previousHintOptions !== undefined) {
      try { cm.setOption("hintOptions", previousHintOptions); } catch { /* the editor is gone */ }
    }
  };
}
