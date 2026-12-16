// The prompt box of every assistant's panel, as in VS Code's: it grows with the text; @
// mentions a file, / uses a prompt (the assistant's commands, when it has them); a pasted,
// dropped or attached image goes with the message; the file open in the editor goes as
// context (its chip turns that off). Below it: the mode (Shift+Tab), the model, the effort,
// send or stop — the modes, models and efforts are the assistant's own (its plugin gives them).

import { h, useState, useRef, useEffect, useI18n } from "/dist/fluxaway.js";
import { IconButton } from "/dist/fluxaway-components.js";
import { fuzzyMatchPath } from "/components/common/QuickOpen.js";
import { WORD, isWrong, lookUp, spellingEnabled } from "/components/common/spelling.js";
import { SpellMenu } from "/components/common/SpellMenu.js";

const IMAGE_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];
const MAX_IMAGE = 5 * 1024 * 1024;
const MAX_HEIGHT = 320;

function readImage(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve({
      name: file.name, media_type: file.type, url: reader.result, data: String(reader.result).split(",")[1],
    });
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

// The words of a prompt with their offsets, for the spell checker — @files, /commands,
// `code` and links are left alone.
function promptWords(text) {
  const masked = text.replace(/`[^`]*`|https?:\/\/\S+|(^|\s)[@/]\S*/g, (m) => " ".repeat(m.length));
  return [...masked.matchAll(WORD)].filter((m) => m[0].length > 1)
    .map((m) => ({ from: m.index, to: m.index + m[0].length, word: m[0] }));
}

// What the text before the caret asks for: a file after @, a prompt at the start (/).
// The prompt as text runs and <mark>s over the misspelled words (the backdrop's content).
function underlined(text, ranges) {
  const parts = [];
  let at = 0;
  ranges.forEach((r, k) => {
    if (r.from > at) parts.push(text.slice(at, r.from));
    parts.push(h("mark", { key: `m${k}`, dataset: { from: String(r.from), to: String(r.to) } }, text.slice(r.from, r.to)));
    at = r.to;
  });
  parts.push(text.slice(at));
  return parts;
}

function lookup(text, caret, files, prompts) {
  const before = text.slice(0, caret);
  const at = /(^|\s)@([^\s@]*)$/.exec(before);
  if (at) {
    const q = at[2];
    // what the path contains as typed comes first (PBM0010/trig), then the fuzzy matches
    const lower = q.toLowerCase();
    const items = q
      ? files.map((p) => ({ p, m: fuzzyMatchPath(q, p), exact: p.toLowerCase().includes(lower) }))
        .filter((x) => x.m || x.exact)
        .sort((a, b) => Number(b.exact) - Number(a.exact) || (b.m?.score ?? 0) - (a.m?.score ?? 0))
        .map((x) => x.p)
      : files;
    return items.length ? { kind: "file", start: caret - q.length - 1, items: items.slice(0, 8) } : null;
  }
  const slash = /^\/([\w:.-]*)$/.exec(before);
  if (slash) {
    const q = slash[1].toLowerCase();
    const items = prompts.filter((p) => p.name.toLowerCase().includes(q))
      .sort((a, b) => Number(b.name.toLowerCase().startsWith(q)) - Number(a.name.toLowerCase().startsWith(q)));
    return items.length ? { kind: "prompt", start: 0, items: items.slice(0, 12) } : null;
  }
  return null;
}

// message keys (an assistant's name — its own commands or skills — comes back from t() as it is)
const SOURCE = { workspace: "assistant.sourceWorkspace", user: "assistant.sourceUser", claude: "Claude Code", codex: "Codex" };

function Option({ kind, item, active, onPick }) {
  const { t } = useI18n();
  const pick = (e) => { e.preventDefault(); onPick(item); }; // mousedown: the box keeps the focus
  if (kind === "file") {
    const name = item.split("/").pop();
    return h("div", { role: "option", "aria-selected": active ? "true" : "false", className: `ce-composer-option${active ? " is-active" : ""}`, onMouseDown: pick },
      h("i", { className: "bi bi-file-earmark" }),
      h("span", { className: "ce-composer-option-name" }, name),
      h("span", { className: "ce-composer-option-more" }, item));
  }
  return h("div", { role: "option", "aria-selected": active ? "true" : "false", className: `ce-composer-option${active ? " is-active" : ""}`, onMouseDown: pick },
    h("code", { className: "ce-composer-option-name" }, `/${item.name}`),
    item.hint && h("span", { className: "ce-composer-option-hint" }, item.hint),
    h("span", { className: "ce-composer-option-more" }, item.description),
    h("span", { className: "ce-composer-option-source" }, SOURCE[item.source] ? t(SOURCE[item.source]) : item.source));
}

export function Composer({
  value, onChange, inputRef, disabled, busy, file, selection, files, prompts = [], mode, onMode,
  model, onModel, effort, onEffort, sendKey, history, onSend, onStop, onClear, canAddWord = false,
  // modes: [{ key, label, short, icon }]; models, efforts: [[value, label, short]] — labels as message keys
  // (or names, which t() gives back as they are); assistant: its name, for the texts that say it
  modes, models, efforts, assistant, placeholder = null,
}) {
  const { t } = useI18n();
  const [menu, setMenu] = useState(null); // {kind, start, end, items, index}
  const [images, setImages] = useState([]);
  const [withFile, setWithFile] = useState(true);
  const [back, setBack] = useState(-1); // where ArrowUp is in the history
  const [fault, setFault] = useState(null);
  const picker = useRef(null);
  const current = modes.find((m) => m.key === mode) ?? modes[0];
  // spelling: a textarea can't underline its own words, so a copy of the text sits behind
  // it, transparent but for the red underlines (marks.text: the text they were found in)
  const backdrop = useRef(null);
  const [marks, setMarks] = useState({ text: "", ranges: [] });
  const [spellAt, setSpellAt] = useState(null); // right-click on an underlined word
  const [recheck, setRecheck] = useState(0);
  const spelling = spellingEnabled();

  useEffect(() => {
    if (!spelling || !value.trim()) { setMarks({ text: value, ranges: [] }); return undefined; }
    let current = true;
    const id = setTimeout(async () => {
      const words = promptWords(value);
      const checked = await lookUp(words.map((w) => w.word));
      if (!current || !checked) return;
      const ta = inputRef.current;
      const typing = ta && document.activeElement === ta ? ta.selectionStart : -1; // the word being typed: not yet
      setMarks({ text: value, ranges: words.filter((w) => isWrong(w.word) && w.to !== typing) });
    }, 450);
    return () => { current = false; clearTimeout(id); };
  }, [value, recheck, spelling]);

  useEffect(() => { // keep the copy scrolled with the box
    if (backdrop.current && inputRef.current) backdrop.current.scrollTop = inputRef.current.scrollTop;
  }, [marks]);

  const underlinedAt = (x, y) => {
    for (const mark of backdrop.current?.querySelectorAll("mark") ?? []) {
      for (const r of mark.getClientRects()) {
        if (x >= r.left && x <= r.right && y >= r.top && y <= r.bottom) {
          return { word: mark.textContent, from: Number(mark.dataset.from), to: Number(mark.dataset.to) };
        }
      }
    }
    return null;
  };

  useEffect(() => { // grow with the text
    const ta = inputRef.current;
    if (!ta) return;
    ta.style.height = "auto";
    ta.style.height = `${Math.min(ta.scrollHeight, MAX_HEIGHT)}px`;
  }, [value]);

  const look = (text, caret) => {
    const found = lookup(text, caret, files, prompts);
    setMenu(found ? { ...found, end: caret, index: 0 } : null);
  };

  const place = (text, caret) => {
    onChange(text);
    requestAnimationFrame(() => {
      const ta = inputRef.current;
      if (ta) { ta.focus(); ta.setSelectionRange(caret, caret); }
    });
  };

  const accept = (item) => {
    const insert = menu.kind === "file" ? `@${item} ` : `/${item.name} `;
    setMenu(null);
    place(value.slice(0, menu.start) + insert + value.slice(menu.end), menu.start + insert.length);
  };

  const mention = () => { // the @ button: as if typed at the caret
    const ta = inputRef.current;
    const caret = ta ? ta.selectionStart : value.length;
    const pad = caret > 0 && !/\s/.test(value[caret - 1]) ? " @" : "@";
    const text = value.slice(0, caret) + pad + value.slice(caret);
    place(text, caret + pad.length);
    look(text, caret + pad.length);
  };

  const cycle = () => onMode(modes[(modes.indexOf(current) + 1) % modes.length].key);

  const submit = () => {
    const text = value.trim();
    if (!text || busy || disabled) return;
    setMenu(null);
    setBack(-1);
    onChange("");
    if (text === "/clear") { onClear(); return; }
    const pictures = images.map(({ media_type, data }) => ({ media_type, data }));
    setImages([]);
    onSend({ text, images: pictures, file: withFile ? file : null, selection: withFile && file ? selection : null });
  };

  const addImages = async (list) => {
    const chosen = [...list].filter((f) => f.type.startsWith("image/"));
    const fit = chosen.filter((f) => IMAGE_TYPES.includes(f.type) && f.size <= MAX_IMAGE);
    setFault(fit.length < chosen.length ? t("assistant.imageLimits") : null);
    const read = await Promise.all(fit.map(readImage));
    setImages((now) => [...now, ...read]);
  };

  const onPaste = (e) => {
    const pasted = [...(e.clipboardData?.items ?? [])].filter((it) => it.kind === "file" && it.type.startsWith("image/"));
    if (!pasted.length) return;
    e.preventDefault();
    addImages(pasted.map((it) => it.getAsFile()).filter(Boolean));
  };

  const onKeyDown = (e) => {
    if (menu) {
      const n = menu.items.length;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        setMenu({ ...menu, index: (menu.index + (e.key === "ArrowDown" ? 1 : n - 1)) % n });
        return;
      }
      const chosen = menu.items[menu.index];
      const complete = menu.kind === "prompt" && value.trim() === `/${chosen.name}`;
      if (e.key === "Enter" && complete) { e.preventDefault(); submit(); return; } // typed in full: send it
      if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); accept(chosen); return; }
      if (e.key === "Escape") { e.preventDefault(); setMenu(null); return; }
    }
    if (e.key === "Tab" && e.shiftKey) { e.preventDefault(); cycle(); return; }
    const enter = e.key === "Enter" && !e.isComposing;
    const sends = sendKey === "ctrl-enter" ? enter && (e.ctrlKey || e.metaKey) : enter && !e.shiftKey;
    if (sends) { e.preventDefault(); submit(); return; }
    // the history: ArrowUp in an empty box (or on a recalled prompt) goes back
    const recalled = back >= 0 && value === history[back];
    if (e.key === "ArrowUp" && (!value || recalled) && back + 1 < history.length) {
      e.preventDefault();
      setBack(back + 1);
      place(history[back + 1], history[back + 1].length);
    } else if (e.key === "ArrowDown" && recalled) {
      e.preventDefault();
      setBack(back - 1);
      const text = back > 0 ? history[back - 1] : "";
      place(text, text.length);
    }
  };

  const modelOptions = models.some(([v]) => v === model) ? models : [...models, [model, model, model]];
  return h("div", {
    className: `ce-composer${disabled ? " is-disabled" : ""}`,
    onDragOver: (e) => { if (e.dataTransfer?.types?.includes("Files")) e.preventDefault(); },
    onDrop: (e) => { if (e.dataTransfer?.files?.length) { e.preventDefault(); addImages(e.dataTransfer.files); } },
  },
    menu && h("div", { className: "ce-composer-menu", role: "listbox" },
      menu.items.map((item, k) => h(Option, {
        key: menu.kind === "file" ? item : item.name, kind: menu.kind, item, active: k === menu.index, onPick: accept,
      }))),
    (file || images.length > 0) && h("div", { className: "ce-composer-chips" },
      file && h("button", {
        type: "button", className: `ce-composer-chip${withFile ? "" : " is-off"}`,
        title: withFile ? t("assistant.fileChipOn", { file, assistant }) : t("assistant.fileChipOff"),
        onClick: () => setWithFile(!withFile),
      },
        h("i", { className: `bi ${withFile ? "bi-eye" : "bi-eye-slash"}` }),
        h("span", null, file.split("/").pop() + (selection ? `:${selection.start}-${selection.end}` : ""))),
      images.map((img, k) => h("span", { key: `${k}-${img.name}`, className: "ce-composer-image", title: img.name },
        h("img", { src: img.url, alt: img.name }),
        h("button", { type: "button", title: t("assistant.remove"), onClick: () => setImages(images.filter((_, j) => j !== k)) },
          h("i", { className: "bi bi-x" }))))),
    h("div", { className: "ce-composer-field" },
      marks.text === value && marks.ranges.length > 0 && h("div", {
        className: "ce-composer-backdrop", ariaHidden: "true", ref: backdrop,
      }, ...underlined(value, marks.ranges), "\n"),
      h("textarea", {
        ref: inputRef, className: "ce-composer-text", rows: 2, value, disabled,
        // ours, in Portuguese, instead of the browser's (Windows usually only has English)
        spellcheck: spelling ? "false" : "true",
        placeholder: disabled ? t("assistant.openFolderFirst") : placeholder ?? t("assistant.composerPlaceholder", { assistant }),
        onInput: (e) => { onChange(e.target.value); setBack(-1); look(e.target.value, e.target.selectionStart); },
        onKeyDown, onPaste,
        onClick: (e) => look(e.target.value, e.target.selectionStart),
        onBlur: () => setMenu(null),
        onScroll: (e) => { if (backdrop.current) backdrop.current.scrollTop = e.target.scrollTop; },
        onContextMenu: (e) => {
          const hit = marks.text === value && underlinedAt(e.clientX, e.clientY);
          if (!hit) return; // the usual menu (copy, paste…)
          e.preventDefault();
          setSpellAt({ cx: e.clientX, cy: e.clientY, ...hit });
        },
      })),
    h(SpellMenu, {
      at: spellAt,
      canAdd: canAddWord,
      onPick: (word) => {
        if (value.slice(spellAt.from, spellAt.to) !== spellAt.word) return;
        place(value.slice(0, spellAt.from) + word + value.slice(spellAt.to), spellAt.from + word.length);
      },
      onDone: () => setRecheck((n) => n + 1),
      onClose: () => setSpellAt(null),
    }),
    fault && h("div", { className: "ce-composer-fault" }, fault),
    h("div", { className: "ce-composer-bar" },
      h("button", {
        type: "button", className: `ce-composer-mode is-${current.key}`,
        title: t("assistant.modeButtonTitle", { mode: t(current.label) }), onClick: cycle,
      }, h("i", { className: `bi ${current.icon}` }), h("span", null, t(current.short))),
      h("select", {
        className: "ce-composer-select", value: model, title: t("assistant.modelSelectTitle"),
        onChange: (e) => onModel(e.target.value),
      }, modelOptions.map(([v, , short]) => h("option", { key: v, value: v }, t(short)))),
      h("select", {
        className: "ce-composer-select", value: effort, title: t("assistant.effortSelectTitle"),
        onChange: (e) => onEffort(e.target.value),
      }, efforts.map(([v, , short]) => h("option", { key: v, value: v }, t(short)))),
      h("span", { className: "ce-composer-gap" }),
      h(IconButton, { label: t("assistant.mention"), variant: "text", disabled, onClick: mention },
        h("i", { className: "bi bi-at" })),
      h(IconButton, { label: t("assistant.attachImage"), variant: "text", disabled, onClick: () => picker.current?.click() },
        h("i", { className: "bi bi-image" })),
      h("input", {
        ref: picker, type: "file", accept: IMAGE_TYPES.join(","), multiple: true, hidden: true,
        onChange: (e) => { addImages(e.target.files); e.target.value = ""; },
      }),
      busy
        ? h(IconButton, { label: t("assistant.stop"), variant: "tonal", onClick: onStop }, h("i", { className: "bi bi-stop-fill" }))
        : h(IconButton, {
          label: t("assistant.send", { key: sendKey === "ctrl-enter" ? "Ctrl+Enter" : "Enter" }), variant: "contained",
          disabled: disabled || !value.trim(), onClick: submit,
        }, h("i", { className: "bi bi-arrow-up" }))));
}
