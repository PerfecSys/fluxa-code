import { h, useState, useEffect, useMemo, useRef, useI18n } from "/dist/fluxaway.js";
import { Dialog, Button, Spinner } from "/dist/fluxaway-components.js";

// Split the typed text into the directory to list and the filter typed after
// the last "/": "/home/da" → list "/home/", filter "da".
function splitInput(input) {
  const idx = input.lastIndexOf("/");
  if (idx === -1) return { dirPart: input, filter: "" }; // e.g. "~" — let the backend resolve it
  return { dirPart: input.slice(0, idx + 1), filter: input.slice(idx + 1) };
}

const ensureSlash = (p) => (p.endsWith("/") ? p : `${p}/`);

// A server-side folder browser that navigates like a shell: type or paste a
// path, the text after the last "/" filters subfolders, ↑/↓ select,
// Enter/Tab descend into the selection, Ctrl+Enter opens the listed folder.
export function FolderPicker({ open, initialPath, recent = [], onClose, onPick }) {
  const { t } = useI18n();
  const [input, setInput] = useState("");
  const [listing, setListing] = useState(null); // { path, parent, dirs }
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [active, setActive] = useState(0);
  const inputRef = useRef(null);
  const listRef = useRef(null);

  const { dirPart, filter } = splitInput(input);

  useEffect(() => {
    if (!open) return;
    // Normalize Windows backslashes: the whole picker splits on "/", and
    // Windows APIs accept forward slashes fine.
    setInput(initialPath ? ensureSlash(initialPath.replace(/\\/g, "/")) : "");
    setError(null);
    setActive(0);
    // setTimeout (macrotask) so this focus lands AFTER Dialog's own
    // queueMicrotask focus-first-element, which would otherwise steal the
    // focus to its close button.
    const id = setTimeout(() => inputRef.current?.focus(), 60);
    return () => clearTimeout(id);
  }, [open]);

  // List the directory part whenever it changes. Typing a filter after the
  // slash doesn't refetch — filtering happens client-side on the last listing.
  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      try {
        const res = await fetch(`/api/fs/browse?path=${encodeURIComponent(dirPart)}`);
        const data = await res.json();
        if (cancelled) return;
        if (!res.ok) throw new Error(data.detail ?? t("layout.listFolderFailed"));
        setListing(data);
        setError(null);
        // First open without a workspace: adopt the resolved home dir.
        setInput((cur) => (cur === "" ? ensureSlash(data.path) : cur));
      } catch (err) {
        if (!cancelled) setError(err.message); // keep the previous listing visible
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [open, dirPart]);

  // Visible items: ".." (when no filter) + subfolders matching the filter,
  // prefix matches ranked before substring matches.
  const items = useMemo(() => {
    if (!listing) return [];
    const out = [];
    if (!filter && listing.parent) out.push({ kind: "up", name: t("layout.parentFolder") });
    const q = filter.toLowerCase();
    const starts = [];
    const contains = [];
    for (const name of listing.dirs) {
      const n = name.toLowerCase();
      if (!q || n.startsWith(q)) starts.push(name);
      else if (n.includes(q)) contains.push(name);
    }
    for (const name of [...starts, ...contains]) out.push({ kind: "dir", name });
    return out;
  }, [listing, filter, t]);

  useEffect(() => { setActive(0); }, [items]);

  if (!open) return null;

  const activeIndex = Math.max(0, Math.min(active, items.length - 1));
  const currentDir = listing?.path ?? dirPart;

  const enter = (item) => {
    if (item.kind === "up") setInput(ensureSlash(listing.parent));
    else setInput(`${ensureSlash(currentDir)}${item.name}/`);
    inputRef.current?.focus();
  };

  const moveActive = (next) => {
    setActive(next);
    queueMicrotask(() => listRef.current?.children[next]?.scrollIntoView({ block: "nearest" }));
  };

  const onKeyDown = (e) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      if (items.length) moveActive(Math.min(activeIndex + 1, items.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      if (items.length) moveActive(Math.max(activeIndex - 1, 0));
    } else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      if (listing && !error) onPick(listing.path);
    } else if (e.key === "Enter" || e.key === "Tab") {
      e.preventDefault();
      // Keep Tab away from the Dialog's document-level focus trap — here it
      // means "descend into the selected folder", not "move focus".
      e.stopPropagation();
      if (items[activeIndex]) enter(items[activeIndex]);
    }
  };

  return h(Dialog, { open, onClose, title: t("layout.pickerTitle") },
    h("div", { className: "ce-picker" },
      recent.length > 0 && h("div", { className: "ce-picker-recent" },
        h("div", { className: "ce-picker-label" }, t("layout.recent")),
        recent.map((f) => h("button", {
          key: f, type: "button", className: "ce-picker-recent-item",
          title: f, onClick: () => onPick(f),
        }, h("i", { className: "bi bi-clock-history" }), h("span", null, f))),
      ),

      listing?.places?.length > 0 && h("div", { className: "ce-picker-places" },
        listing.places.map((place) => h("button", {
          key: place.path,
          type: "button",
          className: "ce-picker-place",
          title: place.path,
          onClick: () => { setInput(ensureSlash(place.path)); inputRef.current?.focus(); },
        },
          h("i", { className: place.label.startsWith("WSL") ? "bi bi-terminal" : "bi bi-house" }),
          place.label,
        )),
      ),

      h("input", {
        ref: inputRef,
        className: "ce-picker-input",
        type: "text",
        value: input,
        placeholder: t("layout.pickerPlaceholder"),
        spellcheck: "false",
        onInput: (e) => setInput(e.target.value.replace(/\\/g, "/")),
        onKeyDown,
      }),

      h("div", { ref: listRef, className: "ce-picker-list" },
        items.map((item, index) => h("button", {
          key: item.kind === "up" ? ".." : item.name,
          type: "button",
          className: `ce-picker-item${item.kind === "up" ? " ce-picker-up" : ""}${index === activeIndex ? " ce-picker-item-active" : ""}`,
          onMouseEnter: () => setActive(index),
          onClick: () => enter(item),
        },
          h("i", { className: item.kind === "up" ? "bi bi-arrow-90deg-up" : "bi bi-folder-fill" }),
          (() => {
            if (item.kind !== "dir" || !filter) return h("span", null, item.name);
            const idx = item.name.toLowerCase().indexOf(filter.toLowerCase());
            if (idx === -1) return h("span", null, item.name);
            return h("span", null,
              item.name.slice(0, idx),
              h("b", null, item.name.slice(idx, idx + filter.length)),
              item.name.slice(idx + filter.length));
          })(),
        )),
        // The Spinner stays mounted (hidden via CSS) and errors use a plain
        // element: h() runs components eagerly, so a component that toggles
        // in and out shifts the hook order inside the Dialog and makes its
        // focus-trap effect re-run — stealing focus from the path input.
        h("div", { className: "ce-picker-loading", style: loading ? undefined : "display: none" },
          h(Spinner, { size: "sm" }), ` ${t("layout.loading")}`),
        !loading && items.length === 0
          && h("p", { className: "ce-picker-empty" },
               filter ? t("layout.noMatchingSubfolders", { filter }) : t("layout.noSubfolders")),
      ),

      error && h("div", { className: "ce-picker-error" }, error),

      h("div", { className: "ce-picker-footer" },
        h("span", { className: "ce-picker-hint" }, t("layout.pickerHint")),
        h("div", { className: "ce-picker-actions" },
          h(Button, { variant: "text", onClick: onClose }, t("layout.cancel")),
          h(Button, {
            variant: "contained",
            disabled: !listing || loading || !!error,
            onClick: () => onPick(listing.path),
          }, t("layout.openThisFolder")),
        ),
      ),
    ),
  );
}
