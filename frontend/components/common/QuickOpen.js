import { h, useState, useEffect, useMemo, useRef, useI18n } from "/dist/fluxaway.js";

const SEGMENT_BOUNDARY = new Set(["/", ".", "-", "_", " "]);
const MAX_RESULTS = 50;

// Greedy in-order fuzzy match of `query` against `target` starting at offset.
// Returns { score, positions } or null. Bonuses reward matches at segment
// starts (after / . - _), camelCase humps and consecutive runs, so "edpane"
// ranks components/editor/EditorPane.js above accidental scattered matches.
function greedyMatch(query, target, offset = 0) {
  const t = target.toLowerCase();
  const positions = [];
  let score = 0;
  let ti = offset;
  let prev = -2;
  for (const c of query) {
    let found = -1;
    while (ti < t.length) {
      if (t[ti] === c) { found = ti; break; }
      ti++;
    }
    if (found === -1) return null;
    let pts = 1;
    if (found === 0 || SEGMENT_BOUNDARY.has(target[found - 1])) pts += 4;
    else if (target[found] !== t[found]) pts += 2; // original char is uppercase → camelCase hump
    if (found === prev + 1) pts += 3;
    score += pts;
    positions.push(found);
    prev = found;
    ti = found + 1;
  }
  return { score, positions };
}

// Match against the basename first (strong bonus — that's what people type),
// falling back to the full path. Shorter paths win ties.
export function fuzzyMatchPath(query, path) {
  const q = query.toLowerCase();
  const baseStart = path.lastIndexOf("/") + 1;
  const inBase = greedyMatch(q, path, baseStart);
  const inPath = greedyMatch(q, path, 0);
  const best = inBase && (!inPath || inBase.score + 8 >= inPath.score)
    ? { score: inBase.score + 8, positions: inBase.positions }
    : inPath;
  if (!best) return null;
  return { score: best.score - path.length * 0.01, positions: best.positions };
}

// Split "a/b/name.js" + matched positions into vdom for the name and dir
// lines, wrapping matched characters in <b>.
function highlight(text, positions, from, to, keyPrefix) {
  const marked = new Set(positions);
  const out = [];
  let run = "";
  let runMarked = null;
  const flush = () => {
    if (run) out.push(runMarked ? h("b", { key: `${keyPrefix}-${out.length}` }, run) : run);
    run = "";
  };
  for (let i = from; i < to; i++) {
    const m = marked.has(i);
    if (m !== runMarked) { flush(); runMarked = m; }
    run += text[i];
  }
  flush();
  return out;
}

export function QuickOpen({ open, files, recent = [], onClose, onPick }) {
  const { t } = useI18n();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef(null);
  const listRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setActive(0);
    queueMicrotask(() => inputRef.current?.focus());
  }, [open]);

  const results = useMemo(() => {
    if (!open) return [];
    const q = query.trim();
    if (!q) {
      // No query: recently opened files first, then the rest in tree order.
      const known = new Set(files);
      const recents = recent.filter((p) => known.has(p));
      const seen = new Set(recents);
      const rest = files.filter((p) => !seen.has(p));
      return [...recents, ...rest].slice(0, MAX_RESULTS).map((path) => ({ path, positions: [] }));
    }
    const scored = [];
    for (const path of files) {
      const m = fuzzyMatchPath(q, path);
      if (m) scored.push({ path, ...m });
    }
    scored.sort((a, b) => b.score - a.score || a.path.length - b.path.length || a.path.localeCompare(b.path));
    return scored.slice(0, MAX_RESULTS);
  }, [open, query, files, recent]);

  if (!open) return null;

  const activeIndex = Math.max(0, Math.min(active, results.length - 1));

  const pick = (path) => {
    onPick(path);
    onClose();
  };

  const moveActive = (next) => {
    setActive(next);
    queueMicrotask(() => {
      listRef.current?.children[next]?.scrollIntoView({ block: "nearest" });
    });
  };

  const onKeyDown = (e) => {
    if (e.key === "Escape") { e.preventDefault(); onClose(); }
    else if (e.key === "ArrowDown") {
      e.preventDefault();
      if (results.length) moveActive(Math.min(activeIndex + 1, results.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (results.length) moveActive(Math.max(activeIndex - 1, 0));
    } else if (e.key === "PageDown") {
      e.preventDefault();
      if (results.length) moveActive(Math.min(activeIndex + 10, results.length - 1));
    } else if (e.key === "PageUp") {
      e.preventDefault();
      if (results.length) moveActive(Math.max(activeIndex - 10, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (results[activeIndex]) pick(results[activeIndex].path);
    }
  };

  return h("div", {
    className: "ce-quickopen-backdrop",
    onMouseDown: (e) => { if (e.target === e.currentTarget) onClose(); },
  },
    h("section", { className: "ce-quickopen", role: "dialog", ariaLabel: t("common.goToFile") },
      h("input", {
        ref: inputRef,
        className: "ce-quickopen-input",
        type: "text",
        placeholder: t("common.quickOpenPlaceholder"),
        value: query,
        spellcheck: "false",
        onInput: (e) => { setQuery(e.target.value); setActive(0); },
        onKeyDown,
      }),
      h("ul", { ref: listRef, className: "ce-quickopen-list", role: "listbox" },
        results.length === 0
          ? h("li", { key: "empty", className: "ce-quickopen-empty" }, t("common.noFilesFound"))
          : results.map((r, index) => {
              const baseStart = r.path.lastIndexOf("/") + 1;
              const dir = baseStart > 0 ? r.path.slice(0, baseStart - 1) : "";
              return h("li", {
                key: r.path,
                role: "option",
                ariaSelected: index === activeIndex ? "true" : "false",
                className: `ce-quickopen-item${index === activeIndex ? " ce-quickopen-item-active" : ""}`,
                onMouseEnter: () => setActive(index),
                onClick: () => pick(r.path),
              },
                h("i", { className: "bi bi-file-earmark-code ce-quickopen-icon" }),
                h("span", { className: "ce-quickopen-name" },
                  highlight(r.path, r.positions, baseStart, r.path.length, "n")),
                dir && h("span", { className: "ce-quickopen-dir" },
                  highlight(r.path, r.positions, 0, baseStart - 1, "d")),
              );
            }),
      ),
      h("div", { className: "ce-quickopen-footer" }, t("common.quickOpenHint")),
    ),
  );
}
