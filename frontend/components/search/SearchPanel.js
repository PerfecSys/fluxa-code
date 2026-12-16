import { h, useState, useEffect, useMemo, useRef, useI18n } from "/dist/fluxaway.js";

// Sidebar panel for workspace-wide content search (Ctrl+Shift+F). Queries the
// backend as you type (debounced), groups matches by file and jumps to the
// exact line/column when a result is clicked.
export function SearchPanel({ active, focusTick, onOpenResult }) {
  const { t } = useI18n();
  const [query, setQuery] = useState("");
  const [caseSensitive, setCaseSensitive] = useState(false);
  const [useRegex, setUseRegex] = useState(false);
  const [withIgnored, setWithIgnored] = useState(false); // what git ignores, in the search too
  const [data, setData] = useState(null); // { results, truncated }
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [collapsed, setCollapsed] = useState({}); // path -> true
  const inputRef = useRef(null);
  const q = query.trim();

  // Refocus whenever the panel is (re)activated via the shortcut/menu.
  useEffect(() => {
    if (active) inputRef.current?.focus();
  }, [active, focusTick]);

  useEffect(() => {
    if (q.length < 2) {
      setData(null);
      setError(null);
      setLoading(false);
      return;
    }
    setLoading(true); // what the last search found stays until this one answers: the list doesn't blink
    const controller = new AbortController();
    const { signal } = controller;
    const timer = setTimeout(async () => {
      try {
        const params = new URLSearchParams({ q, case: caseSensitive, regex: useRegex, ignored: withIgnored });
        const res = await fetch(`/api/fs/search?${params}`, { signal });
        const payload = await res.json();
        if (signal.aborted) return;
        if (!res.ok) throw new Error(payload.detail ?? t("search.failed"));
        setData(payload);
        setError(null);
        setCollapsed({});
      } catch (err) {
        if (!signal.aborted) { setError(err.message); setData(null); }
      } finally {
        if (!signal.aborted) setLoading(false);
      }
    }, 250);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [q, caseSensitive, useRegex, withIgnored]);

  const groups = useMemo(() => {
    if (!data) return [];
    const byPath = new Map();
    for (const r of data.results) {
      if (!byPath.has(r.path)) byPath.set(r.path, []);
      byPath.get(r.path).push(r);
    }
    return [...byPath.entries()].map(([path, matches]) => ({ path, matches }));
  }, [data]);

  const total = data?.results.length ?? 0;

  const toggle = (kind) => (kind === "case" ? setCaseSensitive : setUseRegex)((v) => !v);

  return h("div", { className: "ce-search" },
    h("div", { className: "ce-search-header" },
      h("i", { className: "bi bi-search" }),
      h("span", { className: "ce-search-title" }, t("search.title")),
    ),
    h("div", { className: "ce-search-input-row" },
      h("input", {
        ref: inputRef,
        className: "ce-search-input",
        type: "text",
        placeholder: t("search.placeholder"),
        value: query,
        spellcheck: "false",
        onInput: (e) => setQuery(e.target.value),
      }),
      h("button", {
        type: "button",
        className: `ce-search-toggle${caseSensitive ? " ce-search-toggle-on" : ""}`,
        title: t("search.matchCase"),
        onClick: () => toggle("case"),
      }, "Aa"),
      h("button", {
        type: "button",
        className: `ce-search-toggle${useRegex ? " ce-search-toggle-on" : ""}`,
        title: t("search.regex"),
        onClick: () => toggle("regex"),
      }, ".*"),
      h("button", {
        type: "button",
        className: `ce-search-toggle${withIgnored ? " ce-search-toggle-on" : ""}`,
        title: t("search.withIgnored"),
        ariaPressed: String(withIgnored),
        onClick: () => setWithIgnored((v) => !v),
      }, h("i", { className: "bi bi-eye-slash" })),
    ),

    h("div", { className: "ce-search-status" },
      loading ? t("search.searching")
        : error ? null
        // each count is its own plural; the summary only places them (word order is the language's)
        : data ? t(data.truncated ? "search.summaryPartial" : "search.summary", {
            results: t("search.results", { count: total }),
            files: t("search.files", { count: groups.length }),
          })
        : query.trim().length >= 2 ? "" : t("search.minChars"),
      !loading && !error && data?.skipped > 0 && h("span", { className: "ce-search-skipped" },
        ` ${t("search.skipped", { count: data.skipped })}`),
    ),
    error && h("div", { className: "ce-search-error" }, error),

    h("div", { className: "ce-search-results" },
      groups.map((group) => {
        const isCollapsed = !!collapsed[group.path];
        const name = group.path.split("/").pop();
        const dir = group.path.slice(0, -(name.length)) .replace(/\/$/, "");
        return h("div", { key: group.path, className: "ce-search-group" },
          h("button", {
            type: "button",
            className: "ce-search-file",
            title: group.path,
            onClick: () => setCollapsed((c) => ({ ...c, [group.path]: !isCollapsed })),
          },
            h("i", { className: `bi bi-chevron-${isCollapsed ? "right" : "down"}` }),
            h("span", { className: "ce-search-file-name" }, name),
            dir && h("span", { className: "ce-search-file-dir" }, dir),
            h("span", { className: "ce-search-file-count" }, group.matches.length),
          ),
          !isCollapsed && group.matches.map((m, i) => h("button", {
            key: `${m.line}:${m.col}:${i}`,
            type: "button",
            className: "ce-search-match",
            onClick: () => onOpenResult(m.path, m.line, m.col),
          },
            h("span", { className: "ce-search-line-no" }, m.line),
            h("span", { className: "ce-search-line-text" },
              m.text.slice(0, m.start),
              h("b", null, m.text.slice(m.start, m.end)),
              m.text.slice(m.end),
            ),
          )),
        );
      }),
      data && total === 0 && !loading
        && h("p", { className: "ce-search-empty" }, t("search.empty")),
    ),
  );
}
