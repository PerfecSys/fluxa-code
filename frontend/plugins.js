// The plugin host. Loads the enabled plugins (GET /api/plugins: each one's stylesheets
// and ES module) and keeps what they add to the editor. A plugin's module exports
// activate(ctx); with ctx it registers:
//
//   ctx.registerSidebarView({ id, icon, label, title, render(app) })     a sidebar tab
//   ctx.registerEditor({ id, label, sourceLabel, match(file, app), render(props, app) })
//       another way to edit a file. match → 0 no, 1 offered (a switch in the header),
//       2 the default view, 3 the default even over other plugins' 2. props.insertRef is where the
//       editor puts its insert(text) → true: what app.editorInsert calls while it is on screen
//   ctx.registerCommand({ id, label, section, hint, keywords, run(app) })  the palette
//   ctx.registerHeaderAction({ id, label, icon, title, visible(file, app), active(file, app), run(file, app) })
//   ctx.registerSidePanel({ id, width, minWidth, maxWidth, visible(app), render(app) })
//       a column beside the editor
//   ctx.registerEditorPanel({ id, height, minHeight, visible(file, app), render(file, app) })
//       a panel under the open file's editor, resizable (the Bancos plugin's results)
//   ctx.registerFileOpener({ match(path), open(path, app) })  opening a file it handles
//   ctx.registerFormatter({ id, match(file, app), format(text, file, app), selection })  "Format"
//       (and Shift+Alt+F) for the files it matches: resolves to the new text, or null to leave it;
//       selection: true — it formats only the selected text when there is one
//   ctx.registerCodeEditorExtension({ id, match(file, app), attach(cm, file, app) })  the file's
//       CodeMirror once its code editor opens (autocomplete, keys…); attach may return what undoes it
//   ctx.registerCodeEditorMenu({ id, match(file, app), items(file, app) })  its items at the top
//       of the code editor's right-click menu: [{ label, icon, hint, disabled, onClick }]
//   ctx.registerSettingsSection({ id, icon, label, render(app) })  a section of Settings
//   ctx.registerPrintable({ id, label, match(file, app, view), print(file, app) })  what
//       File → Print… offers for the file; view.custom: the editor showing it
//       ("<plugin>:<id>", or null for the code editor). print with app.print.page / app.print.url
//   ctx.registerAssistant({ id, label, render(app) })  an assistant of the right-hand column (LM
//       Studio, say): the switch at its top lists them, and the one picked fills the column. Its
//       pieces in common are the editor's (components/assistant: renderMarkdown, DiffView). Asking
//       the person something, it shows it as they do (.ce-agent-tool.is-waiting, .ce-proposal-actions):
//       that is how the editor tells of it while the column is closed (TopBar.js)
//   ctx.registerCloseGuard({ id, beforeClose(files, app) })  asked before open files leave the
//       editor, after the questions about unsaved text: resolves to false to keep their tabs
//       (the Bancos plugin's transaction waiting for a commit)
//   ctx.on("workspaceChanged" | "treeChanged" | "fileSaved", fn)
//   ctx.addMessages(locale, dictionary)  its texts in a language ("pt-BR", "en"); its
//       components read them with FluxaWay's useI18n(), other code with ctx.app.t()
//   ctx.refresh()   the plugin's state changed: render the editor again
//
// and reads the editor through ctx.app (see services in app.js): the open folder and
// files, openFile, saveAll() (→ true when every file is on disk: a save that failed or a file whose
// disk version the person kept said why), openSettings(section), toast, prompt, confirm, t… — and the code editor itself:
// editorState() → { text, cursor, selection: [from, to] | null } (offsets in text),
// editorSelect(from, to), editorInsert(text) — this one into a plugin's editor too, when that is
// what shows; false: nothing on screen took the text.
//
// A label, title, section or sourceLabel may be a function — () => ctx.app.t("my.key") —
// read on every render, so it follows the interface's language.

import { i18n } from "./i18n.js";

const registry = {
  sidebarViews: [],
  editors: [],
  commands: [],
  headerActions: [],
  sidePanels: [],
  editorPanels: [],
  fileOpeners: [],
  formatters: [],
  codeEditorExtensions: [],
  codeEditorMenus: [],
  settingsSections: [],
  printables: [],
  assistants: [],
  closeGuards: [],
};
const listeners = new Map(); // event → Set(fn)
let services = null;
let rerender = () => {};

export const contributions = registry;

// A registered text: as given, or what its function says now (see the header).
export function text(value) {
  try { return typeof value === "function" ? value() : value; } catch (err) { console.error(err); return ""; }
}

// The editor's services as of its last render — what plugins see as ctx.app.
export function setServices(app) {
  services = app;
}

export function emit(event, payload) {
  for (const fn of listeners.get(event) ?? []) {
    try { fn(payload, services); } catch (err) { console.error(`[plugin] ${event}:`, err); }
  }
}

// Whether the plugins let these files leave the editor (see registerCloseGuard). One that
// fails doesn't hold the tabs.
export async function mayClose(files) {
  for (const guard of registry.closeGuards) {
    try { if ((await guard.beforeClose(files, services)) === false) return false; } catch (err) { console.error(err); }
  }
  return true;
}

function context(plugin) {
  const add = (list) => (item) => {
    const entry = { ...item, plugin: plugin.id };
    list.push(entry);
    rerender();
    return () => { list.splice(list.indexOf(entry), 1); rerender(); };
  };
  return {
    id: plugin.id,
    registerSidebarView: add(registry.sidebarViews),
    registerEditor: add(registry.editors),
    registerCommand: add(registry.commands),
    registerHeaderAction: add(registry.headerActions),
    registerSidePanel: add(registry.sidePanels),
    registerEditorPanel: add(registry.editorPanels),
    registerFileOpener: add(registry.fileOpeners),
    registerFormatter: add(registry.formatters),
    registerCodeEditorExtension: add(registry.codeEditorExtensions),
    registerCodeEditorMenu: add(registry.codeEditorMenus),
    registerSettingsSection: add(registry.settingsSections),
    registerPrintable: add(registry.printables),
    registerAssistant: add(registry.assistants),
    registerCloseGuard: add(registry.closeGuards),
    on(event, fn) {
      if (!listeners.has(event)) listeners.set(event, new Set());
      listeners.get(event).add(fn);
      return () => listeners.get(event).delete(fn);
    },
    addMessages: (locale, dictionary) => i18n.addMessages(locale, dictionary),
    get app() { return services; },
    refresh: () => rerender(),
  };
}

function addStylesheet(href) {
  if (document.querySelector(`link[data-plugin-css="${href}"]`)) return;
  const link = document.createElement("link");
  link.rel = "stylesheet";
  link.href = href;
  link.dataset.pluginCss = href;
  document.head.appendChild(link);
}

// → the plugins as GET /api/plugins lists them, with `error` set for any whose
// module failed. onChange(): something was registered — render again.
export async function loadPlugins(onChange) {
  rerender = onChange;
  const res = await fetch("/api/plugins").catch(() => null);
  if (!res?.ok) return [];
  const { plugins } = await res.json();
  for (const plugin of plugins) {
    if (!plugin.enabled || !plugin.frontend) continue;
    plugin.styles.forEach(addStylesheet);
    try {
      const mod = await import(plugin.frontend);
      await mod.activate?.(context(plugin));
    } catch (err) {
      console.error(`[plugin ${plugin.id}]`, err);
      plugin.error = `${err.name}: ${err.message}`;
    }
  }
  rerender();
  return plugins;
}

// The editor for a file: the registered one that matches best (see registerEditor),
// or null — the code editor.
export function editorFor(file, app) {
  let best = null;
  for (const editor of registry.editors) {
    let level = 0;
    try { level = Number(editor.match(file, app)) || 0; } catch (err) { console.error(err); }
    if (level > 0 && (!best || level > best.level)) best = { editor, level };
  }
  return best;
}

// Whether a file opens in its plugin editor: the view chosen in the header, else the
// editor's default.
export function showsCustomEditor(file, custom) {
  if (!custom) return false;
  return file.view ? file.view === "custom" : custom.level >= 2;
}
