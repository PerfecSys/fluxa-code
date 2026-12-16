// The prompts and skills, used as /name — the assistant's own (Claude Code's commands in
// .claude/commands/, Codex's prompts in .codex/prompts/…, and the project's skills); an
// extension's (the Bíblia's /biblia:estudo, the Bancos' skills…) are its own and work in the
// conversations opened here. Out of the way until asked for: an empty conversation shows the latest
// conversations and one line that opens them (Prompts) — typing / in the box lists them too, at any
// time (Composer.js). PromptPicker is that window: one source at a time (the extension whose sidebar tab is open
// comes chosen), a search through all of them, and what makes more — install a .skill, a new
// prompt, the example prompts. A click puts /name in the box and closes it; the pencil opens the
// project's file in the editor. intro, none and tip: the assistant's own words.

import { h, useRef, useState, useEffect, useI18n } from "/dist/fluxaway.js";
import { Button, Dialog, IconButton } from "/dist/fluxaway-components.js";

function localized(value, locale) {
  if (!value || typeof value === "string") return value;
  const language = locale.split("-")[0];
  return value[locale] ?? Object.entries(value).find(([k]) => k.split("-")[0] === language)?.[1]
    ?? value.en ?? Object.values(value)[0];
}

// An empty conversation: the latest conversations (recent), and a line that opens the prompts.
// intro: for a first conversation, when there's nothing else to show.
export function Prompts({ recent, count = 0, onBrowse, intro = null }) {
  const { t } = useI18n();
  return h("div", { className: "ce-agent-empty" },
    intro && h("p", { key: "intro" }, intro),
    recent,
    h("button", { type: "button", className: "ce-prompts-open", onClick: onBrowse },
      h("i", { className: "bi bi-slash-lg" }),
      h("span", { className: "ce-prompts-open-label" }, t("assistant.promptsTitle")),
      count > 0 && h("span", { key: "count", className: "ce-prompts-count" }, count),
      h("i", { className: "bi bi-chevron-right" })));
}

export function PromptPicker({
  open, onClose, prompts, onUse, onOpen, onNew, onStarters, onInstallSkill, activePlugin = null, none, tip,
}) {
  const { t } = useI18n();
  const picker = useRef(null);
  const search = useRef(null);
  const [query, setQuery] = useState("");
  const locale = document.documentElement.lang || "pt-BR";
  const mine = prompts.filter((p) => p.source === "workspace");
  // the extensions that bring prompts, in the order they come
  const groups = [];
  for (const p of prompts) {
    if (p.source !== "plugin") continue;
    let group = groups.find((g) => g.id === p.plugin);
    if (!group) groups.push(group = { id: p.plugin, name: localized(p.pluginName, locale) ?? p.plugin, prompts: [] });
    group.prompts.push(p);
  }
  const [chosen, setChosen] = useState("workspace");
  // the extension whose tab is open takes the front; the project when none is
  useEffect(() => {
    setChosen(activePlugin && groups.some((g) => g.id === activePlugin) ? activePlugin : "workspace");
  }, [activePlugin, groups.length]);
  useEffect(() => { // each time it opens: a new search, typed at once
    if (!open) return;
    setQuery("");
    queueMicrotask(() => search.current?.focus());
  }, [open]);
  if (!open) return null;

  const group = groups.find((g) => g.id === chosen);
  // an extension's commands written for the interface's language come first, then the ones for
  // any language (the backend keeps the other languages' out)
  const language = locale.split("-")[0];
  const rank = (p) => (!p.lang ? 1 : p.lang.split("-")[0] === language ? 0 : 2);
  const words = query.trim().toLowerCase();
  // a search goes through all of them (the user's and the assistant's own too); else the chosen source
  const shown = words
    ? prompts.filter((p) => `${p.name} ${p.description ?? ""}`.toLowerCase().includes(words))
    : group ? [...group.prompts].sort((a, b) => rank(a) - rank(b)) : mine;

  // chosen: the box gets /name once the window has closed (and given the focus back)
  const use = (p) => { onClose(); setTimeout(() => onUse(p), 0); };
  const edit = (path) => { onClose(); onOpen(path); };
  const row = (p) => h("div", { key: `${p.source}:${p.plugin ?? ""}:${p.name}`, className: "ce-prompt" },
    h("button", { type: "button", className: "ce-prompt-use", title: t("assistant.usePromptTitle", { name: p.name }), onClick: () => use(p) },
      h("code", null, `/${p.name}`),
      p.hint && h("span", { className: "ce-prompt-hint" }, p.hint),
      h("span", { className: "ce-prompt-desc" }, p.description)),
    p.path && h(IconButton, { label: t("assistant.editPrompt"), variant: "text", onClick: () => edit(p.path) },
      h("i", { className: "bi bi-pencil" })));

  return h(Dialog, { open: true, onClose, title: t("assistant.promptsTitle"), className: "ce-prompt-picker" },
    h("input", {
      ref: search, type: "search", className: "ce-prompt-search", value: query, placeholder: t("assistant.promptsSearch"),
      ariaLabel: t("assistant.promptsSearch"), onInput: (e) => setQuery(e.target.value),
      onKeyDown: (e) => { if (e.key === "Enter" && shown.length) { e.preventDefault(); use(shown[0]); } },
    }),
    !words && groups.length > 0 && h("div", { key: "tabs", className: "ce-prompts-tabs", role: "tablist" },
      [{ id: "workspace", name: t("assistant.promptsProject") }, ...groups].map((g) => h("button", {
        key: g.id, type: "button", role: "tab", ariaSelected: chosen === g.id ? "true" : "false",
        title: g.id === "workspace" ? "" : t("assistant.promptsOfPlugin", { name: g.name }),
        className: `ce-prompts-tab${chosen === g.id ? " is-active" : ""}`, onClick: () => setChosen(g.id),
      }, g.name))),
    h("div", { className: "ce-prompts" },
      shown.length ? shown.map(row)
        : h("div", { key: "none", className: "ce-prompts-none" },
          words ? h("p", null, t("assistant.promptsNoMatch"))
            : [h("p", { key: "text" }, none),
              h(Button, { key: "starters", variant: "outline", onClick: onStarters }, t("assistant.addStarters"))])),
    h("p", { className: "ce-prompts-tip" }, tip),
    h("div", { className: "ce-prompt-picker-actions" },
      onInstallSkill && h(Button, {
        key: "skill", variant: "text", icon: h("i", { className: "bi bi-box-arrow-in-down" }), onClick: () => picker.current?.click(),
      }, t("assistant.installSkill")),
      h(Button, { variant: "text", icon: h("i", { className: "bi bi-plus-lg" }), onClick: () => { onClose(); onNew(); } },
        t("assistant.newPrompt")),
      mine.length > 0 && h(Button, { key: "starters", variant: "text", icon: h("i", { className: "bi bi-stars" }), onClick: onStarters },
        t("assistant.addStarters"))),
    h("input", {
      ref: picker, type: "file", accept: ".skill,.zip", style: "display: none",
      onChange: (e) => {
        const file = e.target.files?.[0];
        e.target.value = ""; // the same file again, later
        if (file) { onClose(); onInstallSkill(file); }
      },
    }));
}
