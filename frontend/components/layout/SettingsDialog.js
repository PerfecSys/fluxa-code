// Settings: what the editor lets you choose, in sections. Every change is saved at once
// (onUpdate → PUT /api/config) and the app follows the saved config: no Save button. A
// text field saves when it's left (Enter or Tab), not on every key.

import { h, useState, useEffect, useI18n } from "/dist/fluxaway.js";
import {
  Dialog, TextField, Select, Button, Alert, Spinner, Switch, PaletteSwitcher, DesignSwitcher,
} from "/dist/fluxaway-components.js";
import { Extensions } from "./Extensions.js";
import { VaultSettings } from "./VaultSettings.js";
import { DEFAULT_KEYS, chordOf, isBindable, keyLabel, resolveBindings } from "../../keybindings.js";

const SECTIONS = [
  ["general", "sliders", "settings.section.general"],
  ["editor", "code-slash", "settings.section.editor"],
  ["terminal", "terminal", "settings.section.terminal"],
  ["shortcuts", "keyboard", "settings.section.shortcuts"],
  ["vault", "safe2", "settings.section.vault"],
  ["extensions", "puzzle", "settings.section.extensions"],
];
const FONT_SIZES = Array.from({ length: 25 }, (_, i) => i + 8); // 8–32, the range Ctrl + wheel moves in
// The Metallic design's finishes (data-metal-theme; Aurum is the design's default)
const METAL_FINISHES = [
  ["aurum", "settings.metal.aurum"],
  ["inox", "settings.metal.inox"],
  ["black-inox", "settings.metal.blackInox"],
  ["bronze", "settings.metal.bronze"],
  ["cobalt", "settings.metal.cobalt"],
  ["cobalt-aurum", "settings.metal.cobaltAurum"],
  ["ferrum", "settings.metal.ferrum"],
];
const TAB_SIZES = [2, 4, 8];

const sizes = (list) => list.map((n) => ({ value: String(n), label: `${n} px` }));

// A text field saved when it's left — typing alone saves nothing.
function CommitField({ value, onCommit, ...props }) {
  const [draft, setDraft] = useState(String(value ?? ""));
  useEffect(() => setDraft(String(value ?? "")), [value]);
  return h(TextField, {
    ...props,
    value: draft,
    onInput: (e) => setDraft(e.target.value),
    onChange: (e) => { if (e.target.value !== String(value ?? "")) onCommit(e.target.value); },
  });
}

function Group({ title, children }) {
  return h("section", { className: "ce-settings-group" },
    title && h("h3", { className: "ce-settings-group-title" }, title),
    children);
}

// A label over a control that has none of its own (FluxaWay's switchers)
function Labeled({ label, children }) {
  return h("div", { className: "ce-settings-field" },
    h("span", { className: "ce-settings-label" }, label),
    children);
}

function General({ config, update, onError }) {
  const { t } = useI18n();
  const [shellMenu, setShellMenu] = useState(null); // { supported, enabled } — Explorer's context menu
  const [command, setCommand] = useState(null); // { supported, enabled, command } — `cfx .` in a terminal
  const [release, setRelease] = useState(null); // { version, latest, url, newer } after "Check now"
  const [checking, setChecking] = useState(false);

  useEffect(() => {
    fetch("/api/config/version").then((r) => r.json()).then(setRelease).catch(() => {});
  }, []);
  const checkNow = async () => {
    setChecking(true);
    try {
      setRelease({ ...(await (await fetch("/api/config/version?check=true&force=true")).json()), checked: true });
    } catch {
      onError(t("settings.updateCheckFailed"));
    } finally {
      setChecking(false);
    }
  };
  const openRelease = () => fetch("/api/config/open-url", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: release.url }),
  }).catch(() => {});

  useEffect(() => {
    fetch("/api/config/context-menu").then((r) => r.json()).then(setShellMenu).catch(() => setShellMenu(null));
    fetch("/api/config/terminal-command").then((r) => r.json()).then(setCommand).catch(() => setCommand(null));
  }, []);

  // They write the Windows registry: each has its own endpoint.
  const toggleWindows = (endpoint, set, failed) => async (enabled) => {
    try {
      const res = await fetch(`/api/config/${endpoint}`, {
        method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ enabled }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail ?? t(failed));
      set(data);
    } catch (err) {
      onError(err.message);
    }
  };
  const toggleShellMenu = toggleWindows("context-menu", setShellMenu, "settings.shellMenuFailed");
  const toggleCommand = toggleWindows("terminal-command", setCommand, "settings.commandFailed");

  return h("div", { className: "ce-settings-groups" },
    h(Group, { key: "language" },
      // each language in its own name, so it can be found whatever the current one is
      h(Select, {
        label: t("settings.language"),
        value: config.language ?? "auto",
        options: [
          { value: "auto", label: t("settings.language.auto") },
          { value: "pt-BR", label: "Português (Brasil)" },
          { value: "en", label: "English" },
        ],
        onChange: (e) => update({ language: e.target.value }),
      }),
    ),
    h(Group, { key: "look", title: t("settings.appearance") },
      h(Select, {
        label: t("settings.theme"),
        value: config.theme ?? "system",
        options: [
          { value: "system", label: t("settings.theme.system") },
          { value: "light", label: t("settings.theme.light") },
          { value: "dark", label: t("settings.theme.dark") },
        ],
        onChange: (e) => update({ theme: e.target.value }),
      }),
      // FluxaWay's own switchers: they apply at once; app.js saves what they pick
      h(Labeled, { label: t("settings.palette") }, h(PaletteSwitcher, null)),
      h(Labeled, { label: t("settings.design") }, h(DesignSwitcher, null)),
      config.design === "metallic" && h(Select, {
        label: t("settings.metalFinish"),
        value: config.metalFinish ?? "aurum",
        options: METAL_FINISHES.map(([value, key]) => ({ value, label: t(key) })),
        onChange: (e) => update({ metalFinish: e.target.value }),
      }),
    ),
    h(Group, { key: "updates", title: t("settings.updates") },
      h("p", { className: "ce-settings-hint" }, t("settings.version", { version: release?.version ?? "…" })),
      h(Switch, {
        label: t("settings.checkUpdates"),
        checked: config.checkUpdates !== false,
        onChange: (e) => update({ checkUpdates: e.target.checked }),
      }),
      h("div", { className: "ce-settings-row" },
        h(Button, { variant: "tonal", disabled: checking, onClick: checkNow },
          checking ? h(Spinner, { size: "sm" }) : t("settings.checkNow")),
        release?.checked && h("span", { className: "ce-settings-hint" },
          release.newer ? t("settings.updateAvailable", { version: release.latest })
            : release.latest ? t("settings.upToDate") : t("settings.noRelease")),
        release?.newer && h(Button, { variant: "text", onClick: openRelease }, t("settings.openRelease")),
      ),
    ),
    shellMenu?.supported && h(Group, { key: "windows", title: t("settings.windows") },
      h(Switch, {
        key: "menu",
        label: t("settings.shellMenu"),
        checked: shellMenu.enabled,
        onChange: (e) => toggleShellMenu(e.target.checked),
      }),
      h("p", { key: "menu-hint", className: "ce-settings-hint" }, t("settings.shellMenuHint")),
      command?.supported && h(Switch, {
        key: "command",
        label: t("settings.command", { command: command.command }),
        checked: command.enabled,
        onChange: (e) => toggleCommand(e.target.checked),
      }),
      command?.supported && h("p", { key: "command-hint", className: "ce-settings-hint" },
        t("settings.commandHint", { command: command.command })),
    ),
  );
}

// Settings → Shortcuts: every command of the window with its key; "Change" records the next
// chord pressed (Esc keeps the old one, Backspace leaves it without a key), "Default" puts
// the original back. Only what differs from the default goes to the config.
function Shortcuts({ config, update, commands }) {
  const { t } = useI18n();
  const [recording, setRecording] = useState(null); // the command id being changed
  const { byId } = resolveBindings(config.keybindings);
  const custom = config.keybindings ?? {};
  const uses = {};
  for (const [id, chord] of Object.entries(byId)) if (chord) (uses[chord] ??= []).push(id);

  const save = (id, chord) => {
    const next = { ...custom };
    if (chord === DEFAULT_KEYS[id]) delete next[id]; else next[id] = chord;
    setRecording(null);
    update({ keybindings: next });
  };
  const onRecord = (id) => (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.key === "Escape") { setRecording(null); return; }
    if (e.key === "Backspace" || e.key === "Delete") { save(id, ""); return; }
    const chord = chordOf(e);
    if (chord && isBindable(chord)) save(id, chord);
  };

  const rows = commands.filter((c) => c.id in DEFAULT_KEYS);
  return h("div", { className: "ce-settings-groups" },
    h("p", { className: "ce-settings-hint" }, t("settings.shortcutsHint")),
    h("div", { className: "ce-shortcuts", role: "table" },
      rows.map((c) => {
        const chord = byId[c.id] ?? "";
        const clash = chord && uses[chord]?.length > 1;
        const changed = chord !== (DEFAULT_KEYS[c.id] ?? "");
        return h("div", { key: c.id, className: `ce-shortcut${clash ? " is-clash" : ""}`, role: "row" },
          h("span", { className: "ce-shortcut-label" }, c.label),
          recording === c.id
            ? h("input", {
              className: "ce-shortcut-record", value: "", placeholder: t("settings.pressKeys"), readOnly: true,
              ref: (el) => el && queueMicrotask(() => el.focus()),
              onKeyDown: onRecord(c.id), onBlur: () => setRecording(null),
            })
            : h("button", {
              type: "button", className: `ce-shortcut-key${chord ? "" : " is-empty"}`,
              title: t("settings.changeShortcut"), onClick: () => setRecording(c.id),
            }, chord ? keyLabel(chord) : t("settings.noShortcut")),
          h("span", { className: "ce-shortcut-tools" },
            clash && h("span", { className: "ce-shortcut-clash", title: t("settings.shortcutClash") }, h("i", { className: "bi bi-exclamation-triangle" })),
            changed && h(Button, { variant: "text", onClick: () => save(c.id, DEFAULT_KEYS[c.id] ?? "") }, t("settings.defaultShortcut")),
          ),
        );
      }),
    ),
  );
}

// "80, 120" as typed, the columns alone: what isn't a column (a letter, 0, a word) goes, with its
// comma — "abc, 5, 90" is "5, 90", not ", 5, 90"
export function rulerColumns(text) {
  const columns = String(text ?? "").split(/[,;\s]+/).map((n) => (/^\d+$/.test(n) ? Number(n) : 0)).filter((n) => n > 0 && n <= 500);
  return [...new Set(columns)].join(", ");
}

function Editor({ config, update }) {
  const { t } = useI18n();
  return h("div", { className: "ce-settings-groups" },
    h(Group, { key: "text" },
      h("div", { className: "ce-settings-row" },
        h(Select, {
          label: t("settings.fontSize"),
          value: String(config.editorFontSize ?? 14),
          options: sizes(FONT_SIZES),
          onChange: (e) => update({ editorFontSize: Number(e.target.value) }),
        }),
        h(Select, {
          label: t("settings.tabSize"),
          value: String(config.editorTabSize ?? 4),
          options: TAB_SIZES.map((n) => ({ value: String(n), label: t("settings.tabSpaces", { count: n }) })),
          onChange: (e) => update({ editorTabSize: Number(e.target.value) }),
        }),
      ),
      h(Switch, {
        label: t("settings.wordWrap"),
        checked: config.editorWordWrap ?? true,
        onChange: (e) => update({ editorWordWrap: e.target.checked }),
      }),
    ),
    h(Group, { key: "code", title: t("settings.codeLook") },
      h(Select, {
        label: t("settings.codeTheme"),
        value: config.editorCodeTheme === "auto" ? "auto" : "dark",
        options: [{ value: "dark", label: t("settings.codeThemeDark") }, { value: "auto", label: t("settings.codeThemeAuto") }],
        onChange: (e) => update({ editorCodeTheme: e.target.value }),
      }),
      h(Switch, {
        label: t("settings.activeLine"),
        checked: config.editorActiveLine ?? true,
        onChange: (e) => update({ editorActiveLine: e.target.checked }),
      }),
      h(Switch, {
        label: t("settings.trailingSpace"),
        checked: config.editorTrailingSpace ?? true,
        onChange: (e) => update({ editorTrailingSpace: e.target.checked }),
      }),
      h(CommitField, {
        label: t("settings.rulers"),
        value: config.editorRulers ?? "",
        placeholder: "80, 120",
        help: t("settings.rulersHelp"),
        onCommit: (value) => update({ editorRulers: rulerColumns(value) }),
      }),
    ),
    h(Group, { key: "files", title: t("settings.files") },
      h(Switch, {
        label: t("settings.autoSave"),
        checked: config.autoSave ?? false,
        onChange: (e) => update({ autoSave: e.target.checked }),
      }),
      h(CommitField, {
        label: t("settings.maxFileSize"),
        type: "number",
        value: config.maxFileSizeKB ?? 2000,
        placeholder: "2000",
        help: t("settings.maxFileSizeHelp"),
        onCommit: (v) => update({ maxFileSizeKB: Number(v) || 2000 }),
      }),
    ),
  );
}

function Terminal({ config, update }) {
  const { t } = useI18n();
  const [shells, setShells] = useState([]);

  useEffect(() => {
    fetch("/api/terminal/shells").then((r) => r.json()).then((d) => setShells(d.shells ?? [])).catch(() => {});
  }, []);

  const current = config.terminalShell ?? "";
  return h(Group, null,
    h(Select, {
      label: t("settings.terminalShell"),
      value: shells.some((s) => s.id === current) ? current : "",
      options: [
        { value: "", label: t("settings.terminalShellDefault", { name: shells[0]?.label ?? "—" }) },
        ...shells.map((s) => ({ value: s.id, label: s.label })),
      ],
      help: t("settings.terminalShellHelp"),
      onChange: (e) => update({ terminalShell: e.target.value }),
    }),
    h(Select, {
      label: t("settings.fontSize"),
      value: String(config.terminalFontSize ?? 13),
      options: sizes(FONT_SIZES),
      onChange: (e) => update({ terminalFontSize: Number(e.target.value) }),
    }),
  );
}

// pluginSections: the plugins' own sections ({ id, icon, label, render }), before Extensions.
export function SettingsDialog({
  section, onSection, onClose, config, onUpdate, plugins, onPlugins, toast, pluginSections = [], commands = [],
  canInstall = true,
}) {
  const { t } = useI18n();
  const [error, setError] = useState(null);
  useEffect(() => setError(null), [section]);

  if (!section) return null;

  const update = (updates) => {
    setError(null);
    return onUpdate(updates).catch((err) => setError(err.message));
  };
  const props = { config, update, onError: setError };
  const content = {
    general: () => h(General, props),
    editor: () => h(Editor, props),
    terminal: () => h(Terminal, props),
    shortcuts: () => h(Shortcuts, { ...props, commands }),
    vault: () => h(VaultSettings, { toast }),
    extensions: () => h(Extensions, { plugins, onPlugins, toast, canInstall }),
    ...Object.fromEntries(pluginSections.map((p) => [p.id, () => p.render()])),
  }[section] ?? (() => null);
  const sections = [
    ...SECTIONS.slice(0, -1).map(([id, icon, label]) => [id, icon, t(label)]),
    ...pluginSections.map((p) => [p.id, p.icon, p.label]),
    ...SECTIONS.slice(-1).map(([id, icon, label]) => [id, icon, t(label)]),
  ];

  return h(Dialog, { open: true, onClose, title: t("settings.title"), size: "lg", className: "ce-settings-dialog" },
    h("div", { className: "ce-settings" },
      h("nav", { className: "ce-settings-nav", ariaLabel: t("settings.title") },
        sections.map(([id, icon, label]) => h("button", {
          key: id, type: "button",
          className: id === section ? "is-active" : "",
          ariaCurrent: id === section ? "page" : null,
          onClick: () => onSection(id),
        }, h("i", { className: `bi bi-${icon}` }), label)),
      ),
      h("div", { className: "ce-settings-body" },
        h("h2", { className: "ce-settings-heading" }, sections.find(([id]) => id === section)?.[2] ?? t("settings.title")),
        error && h(Alert, { variant: "danger" }, error),
        content(),
      ),
    ),
  );
}
