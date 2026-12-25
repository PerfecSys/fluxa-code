import { h, render, useState, useEffect, useCallback, useMemo, useRef, useToast, I18n, useI18n, useLocale, usePalette, useDesign } from "/dist/fluxaway.js";
import { Button, CommandPalette } from "/dist/fluxaway-components.js";
import { languageForPath, isImagePath } from "./data.js";
import { TopBar } from "./components/layout/TopBar.js";
import { SettingsDialog } from "./components/layout/SettingsDialog.js";
import { VaultGate, VAULT_EVENT } from "./components/layout/VaultSettings.js";
import { AccessSignIn, signedOutMeans } from "./components/layout/Access.js";
import { ChooseGate, LinkGate, ServersGate, OFFER_EVENT } from "./components/layout/Company.js";
import { FileTree } from "./components/files/FileTree.js";
import { SearchPanel } from "./components/search/SearchPanel.js";
import { GitPanel } from "./components/git/GitPanel.js";
import { CloneDialog } from "./components/git/CloneDialog.js";
import { AboutDialog } from "./components/layout/AboutDialog.js";
import { installBlame } from "./components/editor/blame.js";
import { EditorPane, activeCodeMirror, codeEditorState, codeEditorSelect, editorInsert } from "./components/editor/EditorPane.js";
import { formatWithPrettier, prettierHandles } from "./components/editor/formatters.js";
import { printPage, printUrl, codePage } from "./print.js";
import { StatusBar } from "./components/layout/StatusBar.js";
import { TerminalPanel, terminals } from "./components/terminal/TerminalPanel.js";
import { cargoManifest, runCommand } from "./components/terminal/runFile.js";
import { ResizeHandle } from "./components/layout/ResizeHandle.js";
import { FolderPicker } from "./components/layout/FolderPicker.js";
import { useChoose, useConfirm, usePrompt } from "./components/common/dialogs.js";
import { useDiskConflict } from "./components/common/DiskConflict.js";
import { Toasts } from "./components/common/Toasts.js";
import { usePersistedState } from "./components/common/usePersistedState.js";
import { QuickOpen } from "./components/common/QuickOpen.js";
import { markdownWords } from "./components/common/words.js";
import { contributions, editorFor, emit, loadPlugins, mayClose, setServices, showsCustomEditor, text } from "./plugins.js";
import { i18n, applyLanguage, t } from "./i18n.js";
import { localized } from "./components/layout/localized.js";
import { chordOf, resolveBindings, keyLabel } from "./keybindings.js";
import { keepStorage } from "./storage.js";
import { stayInTouch } from "./presence.js";

const clamp = (v, min, max) => Math.max(min, Math.min(max, v));

// "a/b/c.txt" → ["a", "a/b"] — every folder on the way to the file.
function ancestorsOf(path) {
  const parts = path.split("/").slice(0, -1);
  const out = [];
  let acc = "";
  for (const part of parts) {
    acc = acc ? `${acc}/${part}` : part;
    out.push(acc);
  }
  return out;
}

// The view each file was last shown in ("custom" — a plugin's editor — or "source"),
// per folder, so a document reopens the way it was left.
function storedView(root, path) {
  try { return JSON.parse(localStorage.getItem(`ce-views:${root}`) ?? "{}")[path] ?? null; } catch { return null; }
}

function storeView(root, path, view) {
  try {
    const views = JSON.parse(localStorage.getItem(`ce-views:${root}`) ?? "{}");
    views[path] = view;
    localStorage.setItem(`ce-views:${root}`, JSON.stringify(views));
  } catch { /* quota, private mode */ }
}

// Flatten the file tree into a list of file paths (skips folders and the root).
// The kinds of symbol with a name in the interface's language (symbol.<kind>); the rest show as
// the backend names them (an SQL object's type).
const SYMBOL_KINDS = new Set(["class", "function", "method", "heading", "key", "item", "type", "module", "rule", "table", "view", "procedure", "package", "trigger", "index", "sequence"]);

// The tab of a picture (ImageView): no text, nothing to save; mtime reloads the view.
function imageTab(path, mtime) {
  return { path, kind: "image", content: "", originalContent: "", language: "image", encoding: "", mtime, view: null };
}

function textTab(root, path, data) {
  return {
    path, content: data.content, originalContent: data.content, language: languageForPath(path),
    encoding: data.encoding, mtime: data.mtime, view: storedView(root, path),
    // Each group can leave a different selection and scroll position in the same open file.
    editorViews: new WeakMap(),
  };
}

function flattenFiles(node, out = []) {
  if (node.children === undefined) {
    if (node.id && node.link !== "dir") out.push(node.id); // a linked folder: what it holds is listed where it is
  } else {
    for (const child of node.children) flattenFiles(child, out);
  }
  return out;
}

function App() {
  const [config, setConfig] = useState(null);
  const [tree, setTree] = useState(null);
  const [openFiles, setOpenFiles] = useState([]); // [{path, content, originalContent, language}]
  // The editor groups (the split editor): each has its tabs, in order, the active one and the
  // pinned ones; a file open in two groups is one entry of openFiles shown twice.
  const [groups, setGroups] = useState([{ id: 1, paths: [], activePath: null, pinned: [] }]);
  const [activeGroupId, setActiveGroupId] = useState(1);
  const activeGroup = groups.find((g) => g.id === activeGroupId) ?? groups[0];
  const activePath = activeGroup.activePath;
  const activeGroupRef = useRef(activeGroupId);
  activeGroupRef.current = activeGroupId;
  const groupsRef = useRef(groups);
  groupsRef.current = groups;
  // Show `path` in the active group (adding its tab there when it is open elsewhere, or new).
  const setActivePath = useCallback((path) => {
    setGroups((gs) => gs.map((g) => (g.id !== activeGroupRef.current ? g
      : { ...g, activePath: path, paths: path && !g.paths.includes(path) ? [...g.paths, path] : g.paths })));
  }, []);
  const [settingsSection, setSettingsSection] = useState(null); // the section Settings shows, or null: closed
  const [folderPickerOpen, setFolderPickerOpen] = useState(false);
  const [savingPath, setSavingPath] = useState(null);
  const [terminalOpen, setTerminalOpen] = useState(false);
  const [terminalMounted, setTerminalMounted] = useState(false);
  const [paletteMode, setPaletteMode] = useState(null); // null | "commands" | "files" | "symbols"
  const [symbols, setSymbols] = useState([]); // Go to symbol: the active file's, while the palette shows
  const [sidebarW, setSidebarW] = usePersistedState("ce-sidebar-w", 260);
  const [chatW, setChatW] = usePersistedState("ce-chat-w", 380);
  const [assistantVisible, setAssistantVisible] = usePersistedState("ce-show-assistant", null);
  const [terminalH, setTerminalH] = usePersistedState("ce-terminal-h", 260);
  const [expandedIds, setExpandedIds] = useState([]);
  const [recentPaths, setRecentPaths] = useState([]); // most recently opened first
  const [sidebarView, setSidebarView] = useState("files"); // "files" | "search" | "git" | a plugin's view id
  const [, setPluginTick] = useState(0); // bump → a plugin registered something or changed its state
  const [plugins, setPlugins] = useState([]); // GET /api/plugins (for Extensions)
  const [sideW, setSideW] = usePersistedState("ce-side-w", {}); // plugin panel id → width
  const [searchFocusTick, setSearchFocusTick] = useState(0);
  const [jumpTo, setJump] = useState(null); // { path, line, col, tick, group }
  // A jump is the group's where it was asked: coming back to a group doesn't jump there again.
  const setJumpTo = useCallback((jump) => setJump({ ...jump, group: activeGroupRef.current }), []);
  const [gitStatus, setGitStatus] = useState(null); // { isRepo, branch, files } | null
  const [gitTick, setGitTick] = useState(0); // bump → GitPanel refetches
  const [blamePaths, setBlamePaths] = useState(() => new Set()); // files showing the blame column (blame.js)
  const [cloneOpen, setCloneOpen] = useState(false); // "Clone repository…" (CloneDialog)
  const [aboutOpen, setAboutOpen] = useState(false); // Help → About Fluxa Code (AboutDialog)
  const [focusCommit, setFocusCommit] = useState(null); // { hash, tick }: the blame column asked for a commit
  const [update, setUpdate] = useState(null); // { version, latest, url } when GitHub has a newer release
  const [cursor, setCursor] = useState(null); // { line, col, selection } of the active editor
  const [assistant, setAssistant] = usePersistedState("ce-assistant", ""); // "<plugin>:<id>" (registerAssistant); "": the first
  const [pluginsLoaded, setPluginsLoaded] = useState(false); // till then, no "no assistant" in the right column
  // The right column shows when there is an assistant, or as the person left it (the top bar's button).
  // The plugins take a moment to load: till then it goes by the last time, so that the editor
  // doesn't open wide and shrink.
  const [hadAssistant, setHadAssistant] = usePersistedState("ce-had-assistant", false);
  const hasAssistant = pluginsLoaded ? contributions.assistants.length > 0 : hadAssistant;
  useEffect(() => { if (pluginsLoaded) setHadAssistant(hasAssistant); }, [pluginsLoaded, hasAssistant]);
  const assistantOpen = assistantVisible ?? hasAssistant;
  // Which workspace root the saved session has been restored for. Saving is
  // suppressed until restore finishes, so an empty initial state can't
  // overwrite the stored session of the previous visit.
  const sessionReadyRef = useRef(null);
  // A file passed to the exe (Explorer's "Abrir com o Fluxa Code", open with): opens on launch.
  const launchFileRef = useRef(new URLSearchParams(location.search).get("open"));
  const { toasts, toast } = useToast();
  const { confirm, dialog: confirmDialog } = useConfirm();
  const { prompt, dialog: promptDialog } = usePrompt();
  const { choose, dialog: chooseDialog } = useChoose();
  const { ask: askDisk, dialog: diskDialog } = useDiskConflict();
  const tr = useI18n(); // the language Root provides

  // This machine asks for the company's vault and nobody connected to it (backend/vault.py's
  // managed()): the window shows the connection alone, until someone does.
  const [vaultLocked, setVaultLocked] = useState(false);
  // What the company closes in this editor — by the vault's policy or by the machine's file
  // (vault.py): the terminal, installing extensions, and the one folder it opens. The server
  // refuses each by itself; here they just aren't offered.
  const [limits, setLimits] = useState({ terminal: false, install: false, folder: null });
  useEffect(() => {
    const read = () => fetch("/api/vault").then((r) => r.json()).then((v) => {
      setVaultLocked(!!v.policy?.locked);
      setLimits({ terminal: !!v.policy?.terminal_blocked, install: !!v.policy?.install_blocked,
        folder: v.managed?.workspace ?? null });
    }).catch(() => {});
    read();
    window.addEventListener(VAULT_EVENT, read); // connected, disconnected: another policy
    return () => window.removeEventListener(VAULT_EVENT, read);
  }, []);

  // The vault names servers the person hasn't said yes to (backend/company.py): asked before the
  // window opens, and over it when that comes up later — connected in Settings, or changed there.
  const [serversOffer, setServersOffer] = useState(null);
  useEffect(() => {
    const told = (e) => setServersOffer(e.detail);
    const ask = () => fetch("/api/access").then((r) => r.json())
      .then((now) => setServersOffer(now.offer ?? null)).catch(() => {});
    window.addEventListener(OFFER_EVENT, told);
    window.addEventListener(VAULT_EVENT, ask);
    return () => {
      window.removeEventListener(OFFER_EVENT, told);
      window.removeEventListener(VAULT_EVENT, ask);
    };
  }, []);

  const rootRef = useRef(null);
  rootRef.current = config?.workspaceRoot ?? null;

  useEffect(() => {
    loadPlugins(() => setPluginTick((t) => t + 1)).then((list) => {
      setPlugins(list);
      setPluginsLoaded(true);
      // a folder that opened while they loaded: tell them now
      if (rootRef.current) {
        emit("workspaceChanged", rootRef.current);
        emit("treeChanged");
      }
    });
  }, []);

  // the stamp of the folders the tree on screen was read from (GET /api/fs/tree): a look at the
  // disk that finds another one reloads it — also a change in the first seconds after opening
  const treeStampRef = useRef(null);
  const loadTree = useCallback(async () => {
    const res = await fetch("/api/fs/tree");
    if (!res.ok) { setTree(null); return; }
    const data = await res.json();
    treeStampRef.current = data.stamp ?? null;
    setTree(data.tree);
    setGitTick((t) => t + 1); // anything that reloads the tree may change git state
    emit("treeChanged"); // …and the plugins' state (Claude Code may have changed their files)
  }, []);

  useEffect(() => {
    (async () => {
      const res = await fetch("/api/config");
      const data = await res.json();
      setConfig(data);
      if (!data.workspaceRoot) setFolderPickerOpen(true);
      // a newer release? (the backend caches the answer; offline just means no news)
      if (data.checkUpdates !== false) {
        try {
          const v = await (await fetch("/api/config/version?check=true")).json();
          if (v.newer && localStorage.getItem("ce-update-skip") !== v.latest) {
            setUpdate(v);
            toast.info(t("app.updateAvailable", { version: v.latest }));
          }
        } catch { /* no network, no news */ }
      }
      // an extension that showed up in the company's Portal: told, never installed by itself
      try {
        const { extensions } = await (await fetch("/api/plugins/news")).json();
        if (extensions?.length) {
          toast.info(t("app.newExtensions", { list: extensions.map((e) => localized(e.name, i18n.locale)).join(", ") }));
        }
      } catch { /* the Portal is out of reach: the next start asks again */ }
    })();
  }, []);

  // The release page in the system's browser (the desktop window has no address bar).
  const openUrl = useCallback((url) => {
    fetch("/api/config/open-url", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }) })
      .catch(() => window.open(url, "_blank"));
  }, []);

  // A change in Settings: saved at once, and the app follows the saved config.
  const saveConfig = useCallback(async (updates) => {
    const res = await fetch("/api/config", {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(updates),
    });
    const saved = await res.json();
    if (!res.ok) throw new Error(saved.detail ?? t("settings.saveFailed"));
    setConfig(saved);
    return saved;
  }, []);

  // Settings → Language (and the first load): the whole interface switches at once.
  useEffect(() => {
    if (config) applyLanguage(config.language);
  }, [config?.language]);

  // Settings → Appearance. Light/dark: FluxaWay's colors follow data-theme; without it,
  // the system's. Palette and design go through FluxaWay's own hooks, the Metallic
  // design's finish through data-metal-theme (Aurum, the default, has none).
  const { setPalette, setCustomColor } = usePalette();
  const { setDesign } = useDesign();
  useEffect(() => {
    const theme = config?.theme;
    if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
    else delete document.documentElement.dataset.theme;
  }, [config?.theme]);
  useEffect(() => {
    if (!config) return;
    if (config.palette === "custom" && config.paletteColor) setCustomColor(config.paletteColor);
    else setPalette(config.palette === "custom" ? "default" : config.palette ?? "default");
  }, [config?.palette, config?.paletteColor]);
  useEffect(() => {
    if (config) setDesign(config.design ?? "fluxaway");
  }, [config?.design]);
  useEffect(() => {
    const finish = config?.metalFinish;
    if (finish && finish !== "aurum") document.documentElement.dataset.metalTheme = finish;
    else delete document.documentElement.dataset.metalTheme;
  }, [config?.metalFinish]);

  // Settings uses FluxaWay's PaletteSwitcher and DesignSwitcher, which apply at once and
  // announce it: what they pick is saved here (the custom color, once the dragging stops).
  const configRef = useRef(config);
  configRef.current = config;
  useEffect(() => {
    let timer = null;
    const onPalette = (e) => {
      const { palette, customColor } = e.detail ?? {};
      const current = configRef.current;
      if (!current) return;
      const color = customColor ?? current.paletteColor ?? ""; // a built-in palette keeps the custom color for later
      if (palette === current.palette && color === (current.paletteColor ?? "")) return;
      clearTimeout(timer);
      timer = setTimeout(() => saveConfig({ palette, paletteColor: color }).catch(() => {}), 300);
    };
    const onDesign = (e) => {
      if (configRef.current && e.detail !== configRef.current.design) saveConfig({ design: e.detail }).catch(() => {});
    };
    window.addEventListener("fluxaway:palettechange", onPalette);
    window.addEventListener("fluxaway:designchange", onDesign);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("fluxaway:palettechange", onPalette);
      window.removeEventListener("fluxaway:designchange", onDesign);
    };
  }, [saveConfig]);

  // Ctrl + mouse wheel over the code editor or the terminal: its font size, saved as
  // Settings saves it once the wheel stops. Elsewhere it does nothing — no page zoom
  // (a plugin may zoom its own view: Documentos zooms the page).
  useEffect(() => {
    let acc = 0;
    let timer = null;
    const zoom = (key, step) => {
      const current = configRef.current;
      if (!current) return;
      const size = clamp((current[key] ?? 14) + step, 8, 32);
      if (size === current[key]) return;
      configRef.current = { ...current, [key]: size }; // the next wheel event comes before the render
      setConfig(configRef.current);
      clearTimeout(timer);
      timer = setTimeout(() => {
        fetch("/api/config", {
          method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ [key]: size }),
        }).catch(() => {});
      }, 400);
    };
    const onWheel = (e) => {
      if (!e.ctrlKey) return;
      e.preventDefault();
      const key = e.target.closest?.(".ce-editor-cm .CodeMirror") ? "editorFontSize"
        : e.target.closest?.(".ce-terminal-body") ? "terminalFontSize" : null;
      if (!key) return;
      e.stopPropagation(); // the terminal would scroll its history
      acc += e.deltaMode === 1 ? e.deltaY * 40 : e.deltaY; // lines → pixels
      if (Math.abs(acc) < 50) return; // a touchpad pinch comes in small steps
      zoom(key, acc < 0 ? 1 : -1);
      acc = 0;
    };
    window.addEventListener("wheel", onWheel, { capture: true, passive: false });
    return () => {
      clearTimeout(timer);
      window.removeEventListener("wheel", onWheel, { capture: true });
    };
  }, []);

  useEffect(() => {
    emit("workspaceChanged", config?.workspaceRoot ?? null);
    if (config?.workspaceRoot) loadTree();
  }, [config?.workspaceRoot]);

  // Restore the saved session (open tabs, active file, expanded folders) when a
  // workspace opens. Files that no longer exist are silently skipped.
  useEffect(() => {
    const root = config?.workspaceRoot;
    if (!root || sessionReadyRef.current === root) return;
    sessionReadyRef.current = null;

    let session = null;
    try { session = JSON.parse(localStorage.getItem(`ce-session:${root}`) ?? "null"); } catch { /* corrupt entry */ }
    // the groups of the saved session; an older session had one list of tabs
    const savedGroups = session?.groups?.length ? session.groups
      : [{ paths: session?.openPaths ?? [], activePath: session?.activePath ?? null, pinned: [] }];
    const launchFile = launchFileRef.current;
    if (launchFile) {
      launchFileRef.current = null;
      history.replaceState(null, "", location.pathname); // a reload doesn't reopen it
    }
    setExpandedIds([...(session?.expanded ?? []), ...(launchFile ? ancestorsOf(launchFile) : [])]);
    setRecentPaths(session?.recentPaths ?? []);
    setCursor(null);

    let cancelled = false;
    (async () => {
      const loaded = [];
      const paths = [...new Set(savedGroups.flatMap((g) => g.paths))];
      for (const path of launchFile && !paths.includes(launchFile) ? [...paths, launchFile] : paths) {
        try {
          if (isImagePath(path)) {
            const stat = await fetch("/api/fs/stat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ paths: [path] }) });
            const mtime = stat.ok ? (await stat.json()).files[path] : null;
            if (mtime != null) loaded.push(imageTab(path, mtime));
            continue;
          }
          const res = await fetch(`/api/fs/file?path=${encodeURIComponent(path)}`);
          if (!res.ok) continue;
          const data = await res.json();
          loaded.push(textTab(root, path, data));
        } catch { /* skip unreadable file */ }
      }
      if (cancelled) return; // switched folders meanwhile
      if (loaded.length) {
        setOpenFiles(loaded);
        const has = (path) => loaded.some((f) => f.path === path);
        let next = savedGroups.map((g, i) => {
          const paths = g.paths.filter(has);
          return { id: i + 1, paths, activePath: has(g.activePath) ? g.activePath : paths[paths.length - 1] ?? null, pinned: (g.pinned ?? []).filter(has) };
        }).filter((g, i) => g.paths.length || i === 0);
        if (!next.length) next = [{ id: 1, paths: [], activePath: null, pinned: [] }];
        let activeId = next[Math.min(session?.activeGroup ?? 0, next.length - 1)]?.id ?? next[0].id;
        if (launchFile && has(launchFile)) {
          const home = next.find((g) => g.paths.includes(launchFile)) ?? next[0];
          if (!home.paths.includes(launchFile)) home.paths.push(launchFile);
          home.activePath = launchFile;
          activeId = home.id;
        }
        setGroups(next);
        setActiveGroupId(activeId);
      }
      sessionReadyRef.current = root;
    })();
    return () => { cancelled = true; };
  }, [config?.workspaceRoot]);

  // Keep the saved session up to date (only after restore finished for this root).
  useEffect(() => {
    const root = config?.workspaceRoot;
    if (!root || sessionReadyRef.current !== root) return;
    const session = {
      groups: groups.map((g) => ({ paths: g.paths, activePath: g.activePath, pinned: g.pinned })),
      activeGroup: Math.max(0, groups.findIndex((g) => g.id === activeGroupId)),
      expanded: expandedIds, recentPaths,
    };
    try { localStorage.setItem(`ce-session:${root}`, JSON.stringify(session)); } catch { /* quota */ }
  }, [groups, activeGroupId, expandedIds, recentPaths, config?.workspaceRoot]);

  const revealPath = useCallback((path) => {
    const ancestors = ancestorsOf(path);
    if (ancestors.length === 0) return;
    setExpandedIds((ids) => Array.from(new Set([...ids, ...ancestors])));
  }, []);

  const openFileByPath = useCallback(async (path) => {
    const root = rootRef.current;
    revealPath(path);
    if (openFiles.some((f) => f.path === path)) {
      setActivePath(path);
      return;
    }
    // a file a plugin handles itself (a .docx becomes a document, a .skill goes into Claude Code's skills)
    const opener = contributions.fileOpeners.find((o) => o.match(path));
    if (opener) {
      opener.open(path, servicesRef.current);
      return;
    }
    setRecentPaths((r) => [path, ...r.filter((p) => p !== path)].slice(0, 30));
    // a picture: a tab that shows it (ImageView), nothing to edit
    if (isImagePath(path)) {
      const stat = await fetch("/api/fs/stat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ paths: [path] }) });
      const mtime = stat.ok ? (await stat.json()).files[path] : null;
      if (root !== rootRef.current) return;
      if (mtime == null) { toast.error(t("app.openFailed")); return; }
      setOpenFiles((files) => [...files, imageTab(path, mtime)]);
      setActivePath(path);
      return;
    }
    const res = await fetch(`/api/fs/file?path=${encodeURIComponent(path)}`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      if (root !== rootRef.current) return;
      toast.error(err.detail ?? t("app.openFailed"));
      return;
    }
    const data = await res.json();
    if (root !== rootRef.current) return;
    setOpenFiles((files) => [...files, textTab(root, path, data)]);
    setActivePath(path);
  }, [openFiles, toast, revealPath]);

  // Change an open file — and what openFilesRef says of it at once: whoever reads it next (a save
  // waiting its turn, the check of the disk) mustn't see it as it was before the change.
  const patchFile = useCallback((path, patch) => {
    const apply = (files) => files.map((f) => (f.path === path ? { ...f, ...patch } : f));
    openFilesRef.current = apply(openFilesRef.current);
    setOpenFiles(apply);
  }, []);

  // Put `content` in an open file as what is on disk — through the live CodeMirror when the
  // file is the one showing, so the cursor, the scroll and the undo history survive (a
  // setValue by the component's value sync would send the cursor to the top).
  const replaceContent = useCallback((path, content, { mtime, encoding } = {}) => {
    const cm = activeCodeMirror();
    const showing = cm && openFilesRef.current.find((f) => f.path === path && f.path === activePathRef.current);
    if (showing && cm.getValue() !== content) {
      const cursor = cm.getCursor();
      const scroll = cm.getScrollInfo();
      cm.setValue(content); // → onChange → the file's content
      cm.setCursor({ line: Math.min(cursor.line, cm.lineCount() - 1), ch: cursor.ch });
      cm.scrollTo(scroll.left, scroll.top);
    }
    patchFile(path, {
      content, originalContent: content, undecided: null,
      ...(mtime !== undefined ? { mtime } : {}), ...(encoding ? { encoding } : {}),
    });
  }, [patchFile]);

  // After the assistant changed files: the tree, and every open file with no unsaved
  // edits reloads from disk (one being edited keeps the user's text).
  const reloadFromDisk = useCallback(async () => {
    loadTree();
    const fresh = await Promise.all(openFiles.map(async (f) => {
      if (f.kind === "image" || f.content !== f.originalContent) return null;
      const res = await fetch(`/api/fs/file?path=${encodeURIComponent(f.path)}`).catch(() => null);
      return res && res.ok ? { path: f.path, ...(await res.json()) } : null;
    }));
    for (const f of fresh.filter(Boolean)) {
      const current = openFilesRef.current.find((x) => x.path === f.path);
      if (current && current.content === current.originalContent && f.content !== current.content) replaceContent(f.path, f.content, { mtime: f.mtime, encoding: f.encoding });
      else if (current && current.content === current.originalContent && f.mtime !== current.mtime) patchFile(f.path, { mtime: f.mtime });
      // one with changes here keeps the version it was made from: saving it asks
    }
  }, [openFiles, loadTree, replaceContent, patchFile]);

  // The window is in front: every few seconds, what changed on disk outside the editor — a
  // terminal, Claude Code in another window, another program. A clean file reloads by itself;
  // one being edited asks before its text is replaced; a file that is gone says so once. A
  // change in any folder reloads the tree.
  const openFilesRef = useRef(openFiles);
  openFilesRef.current = openFiles;
  const activePathRef = useRef(activePath);
  activePathRef.current = activePath;
  // The editor's own saves, for the check not to take one for a change from outside: between
  // the file's new time on disk and the answer that brings it here, the two differ.
  const savesRef = useRef(new Map()); // path → { running, done }
  const savesOf = (path) => savesRef.current.get(path) ?? { running: 0, done: 0 };

  // A file whose version on disk isn't the one its text here was made from (its mtime): which
  // stays. The same question whether the check of the disk saw it or a save was refused for it
  // (PUT /api/fs/file → 409, nothing written) — and one at a time per file: whoever comes while
  // it is open waits for the answer. Resolves to "mine" (the disk's version may be written over:
  // the file's mtime is now that one), "same" (the disk has this text already), "disk" (its text
  // is here now) or null (decided later: the file's `undecided` keeps the version not to ask
  // about again, and autosave leaves the file alone; saving by hand asks again).
  //   version: the disk's mtime as the check or the refusal told it; saving: from a save.
  const questionsRef = useRef(new Map()); // path → the promise of the answer
  const decideWithDisk = useCallback((path, version, { saving = false } = {}) => {
    const open = questionsRef.current.get(path);
    if (open) return open;
    const decision = (async () => {
      const res = await fetch(`/api/fs/file?path=${encodeURIComponent(path)}`).catch(() => null);
      const disk = res ? await res.json().catch(() => ({})) : null;
      const file = openFilesRef.current.find((f) => f.path === path);
      if (!res && saving) toast.error(t("app.saveFailed"));
      if (!file || !res) return null;
      if (res.status === 404) { // gone: nothing there to lose
        patchFile(path, { mtime: null, undecided: null });
        toast.info(t("app.deletedOnDisk", { path }));
        return "mine";
      }
      const dirty = file.content !== file.originalContent;
      if (res.ok) {
        version = disk.mtime;
        if (disk.content === file.content) {
          patchFile(path, { originalContent: disk.content, mtime: version, encoding: disk.encoding, undecided: null });
          return "same";
        }
        if (!dirty) { replaceContent(path, disk.content, { mtime: version, encoding: disk.encoding }); return "disk"; }
        if (disk.content === file.originalContent) { // touched, not changed: nothing of anyone else's to lose
          patchFile(path, { mtime: version, encoding: disk.encoding, undecided: null });
          return "mine";
        }
      } else if (!dirty) { // it can't be shown here anymore (binary now, too big): a save asks, if any
        patchFile(path, { undecided: version });
        return null;
      }
      // the person's changes against another text — or against a file that can't be shown
      // here anymore (binary now, too big): theirs or later, then; its tab in front, to be seen
      const home = groupsRef.current.find((g) => g.id === activeGroupRef.current && g.paths.includes(path))
        ?? groupsRef.current.find((g) => g.paths.includes(path));
      if (home) {
        setActiveGroupId(home.id);
        setGroups((gs) => gs.map((g) => (g.id === home.id ? { ...g, activePath: path } : g)));
      }
      const answer = await askDisk({
        path, mine: file.content, saving,
        disk: res.ok ? disk.content : null, reason: res.ok ? null : disk.detail ?? null,
      });
      if (answer === "mine") patchFile(path, { mtime: version, undecided: null });
      else if (answer === "disk") replaceContent(path, disk.content, { mtime: version, encoding: disk.encoding });
      else {
        patchFile(path, { undecided: version });
        toast.info(t("app.disk.notYet", { path }));
      }
      return answer;
    })();
    questionsRef.current.set(path, decision);
    const done = () => { if (questionsRef.current.get(path) === decision) questionsRef.current.delete(path); };
    decision.then(done, done);
    return decision;
  }, [toast, askDisk, replaceContent, patchFile]);

  const externalChange = useCallback(async (path, mtime) => {
    const file = openFilesRef.current.find((f) => f.path === path);
    if (!file || file.mtime === mtime || questionsRef.current.has(path)) return;
    if (mtime != null && file.undecided === mtime) return; // asked about already: the person decides when saving
    if (mtime == null) { patchFile(path, { mtime: null }); toast.info(t("app.deletedOnDisk", { path })); return; }
    if (file.kind === "image") { patchFile(path, { mtime }); return; } // the view reloads by the mtime
    await decideWithDisk(path, mtime);
  }, [toast, decideWithDisk, patchFile]);

  const checkDiskRef = useRef(null); // looks at the disk now, not at the next turn
  useEffect(() => {
    if (!config?.workspaceRoot) return;
    let busy = false;
    const check = async () => {
      if (busy || document.hidden) return;
      busy = true;
      try {
        const watched = openFilesRef.current.filter((f) => f.mtime != null);
        const saved = new Map(watched.map((f) => [f.path, savesOf(f.path).done]));
        const res = await fetch("/api/fs/stat", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ paths: watched.map((f) => f.path) }),
        });
        if (!res.ok) return;
        const data = await res.json();
        if (treeStampRef.current === null) treeStampRef.current = data.tree;
        else if (data.tree !== treeStampRef.current) {
          treeStampRef.current = data.tree; // asked once: the reload brings its own
          loadTree();
        }
        for (const f of watched) {
          const { running, done } = savesOf(f.path);
          if (running || done !== saved.get(f.path)) continue; // saved meanwhile: the next look tells
          const mtime = data.files[f.path];
          if (mtime !== f.mtime) await externalChange(f.path, mtime ?? null);
        }
      } catch { /* the server is away for a moment */ } finally {
        busy = false;
      }
    };
    checkDiskRef.current = check;
    const timer = setInterval(check, 4000);
    window.addEventListener("focus", check);
    return () => { checkDiskRef.current = null; clearInterval(timer); window.removeEventListener("focus", check); };
  }, [config?.workspaceRoot, loadTree, externalChange]);

  // …and what git sees: a file edited, staged or committed outside changes no folder, so the tree
  // stays the same. Asked apart because git takes its time in a big repository: the longer an
  // answer takes, the longer until the next question.
  const gitStatusRef = useRef(gitStatus);
  gitStatusRef.current = gitStatus;
  // git sees something else (a merge, a stash, a checkout): the open files may be others too
  useEffect(() => { checkDiskRef.current?.(); }, [gitStatus?.stamp]);
  useEffect(() => {
    if (!config?.workspaceRoot) return;
    let timer = null;
    let busy = false;
    let stopped = false;
    let asked; // the stamp the panel was already told about: once is enough if its status fails
    const check = async () => {
      if (busy) return;
      clearTimeout(timer);
      let wait = 4000;
      if (!document.hidden) {
        busy = true;
        const started = performance.now();
        try {
          const res = await fetch("/api/git/stamp");
          const { stamp } = res.ok ? await res.json() : {};
          if (stamp !== undefined && !stopped) {
            if (stamp === (gitStatusRef.current?.stamp ?? null)) asked = undefined;
            else if (stamp !== asked) { asked = stamp; setGitTick((t) => t + 1); }
          }
        } catch { /* the server is away for a moment */ } finally {
          busy = false;
        }
        wait = Math.min(Math.max(wait, (performance.now() - started) * 20), 60000);
      }
      if (!stopped) timer = setTimeout(check, wait);
    };
    timer = setTimeout(check, 4000);
    window.addEventListener("focus", check);
    return () => { stopped = true; clearTimeout(timer); window.removeEventListener("focus", check); };
  }, [config?.workspaceRoot]);

  const handleEditorChange = useCallback((path, content) => {
    setOpenFiles((files) => files.map((f) => (f.path === path ? { ...f, content } : f)));
  }, []);

  const handleLanguageChange = useCallback((path, language) => {
    setOpenFiles((files) => files.map((f) => (f.path === path ? { ...f, language } : f)));
  }, []);

  // A file with a plugin's editor: "custom" (that editor) or "source" (the code editor).
  const handleViewChange = useCallback((path, view) => {
    setOpenFiles((files) => files.map((f) => (f.path === path ? { ...f, view } : f)));
    if (rootRef.current) storeView(rootRef.current, path, view);
  }, []);

  // Save a file: true when its text is on disk (or there was nothing to save), false when it
  // isn't — the save failed and said why, the disk has another version that stays (or whose text
  // is here now). Whoever goes on after a save (F5, "Mark resolved", publishing) goes on on true
  // alone. auto: autosave's, which leaves alone a file whose question was put off.
  const saveNow = useCallback(async (path, { silent = false, auto = false } = {}) => {
    const open = questionsRef.current.get(path);
    const asked = open && (await open);
    if (open && (asked === null || asked === "disk")) return false; // the person was asked just now: that is the answer
    for (;;) {
      const file = openFilesRef.current.find((f) => f.path === path);
      if (!file) return false;
      if (file.content === file.originalContent) return true;
      if (auto && file.undecided != null) return false;
      const saved = file.content; // what actually goes to disk — the user may keep typing during the PUT
      setSavingPath(path);
      const before = savesOf(path);
      savesRef.current.set(path, { ...before, running: before.running + 1 });
      let res = null;
      let result = {};
      try {
        res = await fetch(`/api/fs/file?path=${encodeURIComponent(path)}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          // the version it was made from: a file changed since isn't written over (409)
          body: JSON.stringify({ content: saved, encoding: file.encoding ?? "utf-8", mtime: file.mtime }),
        });
        result = await res.json().catch(() => ({}));
      } catch { /* the server is away: said below */ } finally {
        const { running, done } = savesOf(path);
        savesRef.current.set(path, { running: running - 1, done: done + 1 });
        setSavingPath(null);
      }
      if (res?.ok) {
        patchFile(path, { originalContent: saved, mtime: result.mtime ?? file.mtime, undecided: null });
        setGitTick((t) => t + 1);
        emit("fileSaved", path);
        if (!silent) toast.success(t("app.saved", { path }));
        return true;
      }
      if (res?.status === 409 && result.changed) {
        const answer = await decideWithDisk(path, result.mtime, { saving: true });
        if (answer === "mine") continue; // again, over the version the person saw
        if (answer === "same" && !silent) toast.success(t("app.saved", { path }));
        return answer === "same";
      }
      if (result.mtime !== undefined) patchFile(path, { mtime: result.mtime }); // what was left there is this save's
      toast.error(result.detail ?? t("app.saveFailed"));
      return false;
    }
  }, [toast, decideWithDisk, patchFile]);

  // One save at a time per file: the next one goes with the version the last one left on disk.
  const turnsRef = useRef(new Map()); // path → the last save asked for
  const handleSave = useCallback((path, options) => {
    const run = () => saveNow(path, options);
    const turn = (turnsRef.current.get(path) ?? Promise.resolve(true)).then(run, run);
    turnsRef.current.set(path, turn);
    const done = () => { if (turnsRef.current.get(path) === turn) turnsRef.current.delete(path); };
    turn.then(done, done);
    return turn;
  }, [saveNow]);

  // "Mark resolved" in the editor's conflict bar: the file goes to disk, then to the index — if the
  // disk has the text shown here. A clean file may be behind it: git has just written the conflict there.
  const resolveConflict = useCallback(async (path) => {
    if (!(await handleSave(path, { silent: true }))) return; // what goes to the index is what is on disk
    const answer = await decideWithDisk(path);
    const file = openFilesRef.current.find((f) => f.path === path);
    const clean = !!file && file.content === file.originalContent;
    if (answer === "disk") toast.info(t("app.conflictChanged", { path }));
    else if (answer === null && clean) toast.error(t("app.openFailed")); // no answer from the server, or not text anymore
    if (answer !== "same" && !(answer === "mine" && clean)) return; // "mine" and clean: gone from the disk
    try {
      const res = await fetch("/api/git/stage", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ paths: [path] }),
      });
      if (!res.ok) throw new Error((await res.json()).detail ?? t("git.commandFailed", { command: "stage" }));
      toast.success(t("app.conflictResolved", { path }));
    } catch (err) {
      toast.error(err.message);
    }
    setGitTick((t) => t + 1);
  }, [handleSave, decideWithDisk, toast]);

  // Auto-save: quiet save of every dirty tab ~1.2s after the last edit.
  // Any change to openFiles resets the timer, so it fires when typing pauses.
  useEffect(() => {
    if (!config?.autoSave) return;
    // not one whose question was put off: the person decides when saving it
    const dirty = openFiles.filter((f) => f.content !== f.originalContent && f.undecided == null);
    if (dirty.length === 0) return;
    const id = setTimeout(() => {
      for (const f of dirty) handleSave(f.path, { silent: true, auto: true });
    }, 1200);
    return () => clearTimeout(id);
  }, [openFiles, config?.autoSave, handleSave]);

  // true when every file is on disk (plugins: app.saveAll() before what reads the files there)
  const handleSaveAll = useCallback(async () => {
    let all = true;
    for (const f of openFilesRef.current) {
      if (f.content !== f.originalContent && !(await handleSave(f.path))) all = false;
    }
    return all;
  }, [handleSave]);

  // Reformat the whole active document: a plugin's formatter for the file (registerFormatter)
  // or the backend's (SQL/JSON). Goes through the live CodeMirror instance so undo history,
  // cursor and scroll survive.
  const formatDocument = useCallback(async () => {
    const file = openFiles.find((f) => f.path === activePath);
    if (!file) return;
    const cm = activeCodeMirror();
    const code = cm ? cm.getValue() : file.content;
    const app = servicesRef.current;
    const plugin = contributions.formatters.find((f) => { try { return !!f.match(file, app); } catch { return false; } });
    let formatted;
    if (plugin) {
      try {
        formatted = await plugin.format(code, file, app);
      } catch (err) {
        toast.error(err.message || t("app.formatFailed"));
        return;
      }
      if (formatted == null) return; // the plugin said why
    } else if (prettierHandles(file.language)) {
      try {
        formatted = await formatWithPrettier(code, file.language, { tabSize: config?.editorTabSize ?? 4, path: file.path });
      } catch (err) {
        toast.error(String(err.message || t("app.formatFailed")).split("\n")[0]);
        return;
      }
    } else {
      const res = await fetch("/api/fs/format", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code, language: file.language }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        toast.error(err.detail ?? t("app.formatFailed"));
        return;
      }
      ({ formatted } = await res.json());
    }
    if (formatted === code) {
      toast.success(t("app.alreadyFormatted"));
      return;
    }
    if (cm) {
      const cursor = cm.getCursor();
      const scroll = cm.getScrollInfo();
      cm.setValue(formatted); // fires FullCodeEditor's onChange
      cm.setCursor({ line: Math.min(cursor.line, cm.lineCount() - 1), ch: cursor.ch });
      cm.scrollTo(scroll.left, scroll.top);
      cm.focus();
    } else {
      handleEditorChange(file.path, formatted);
    }
  }, [openFiles, activePath, toast, handleEditorChange, config?.editorTabSize]);

  // Go to symbol… (Ctrl+Shift+O): the active file's declarations (backend/symbols.py) in the
  // palette; picking one jumps to its line.
  const openSymbols = useCallback(async () => {
    const file = openFiles.find((f) => f.path === activePath);
    if (!file || file.kind === "image") return;
    const cm = activeCodeMirror();
    const res = await fetch("/api/fs/symbols", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: cm ? cm.getValue() : file.content, language: file.language }),
    }).catch(() => null);
    if (!res?.ok) return;
    const { symbols: found } = await res.json();
    if (!found.length) { toast.info(t("app.noSymbols")); return; }
    setSymbols(found);
    setPaletteMode("symbols");
  }, [openFiles, activePath, toast]);

  // Run file (F5): the active file in the active terminal session — saved first — by the
  // program its extension asks for, in the shell's own spelling (components/terminal/runFile.js).
  // The terminal dock asks to be shown when it is hidden (terminals.requestOpen).
  useEffect(() => {
    terminals.requestOpen = limits.terminal ? null : () => { setTerminalMounted(true); setTerminalOpen(true); };
    return () => { terminals.requestOpen = null; };
  }, [limits.terminal]);
  const runFile = useCallback(async () => {
    const file = openFiles.find((f) => f.path === activePath);
    if (!file || file.kind === "image") { toast.info(t("app.runNothing")); return; }
    // the file on disk is what runs: not saved, not run (the save said why)
    if (file.content !== file.originalContent && !(await handleSave(file.path, { silent: true }))) return;
    const ext = file.path.split(".").pop().toLowerCase();
    const { kind } = await terminals.activeShell(config?.terminalShell);
    const command = runCommand({
      root: rootRef.current ?? "", path: file.path, kind,
      manifest: ext === "rs" ? await cargoManifest(file.path) : null,
    });
    if (!command) { toast.info(t("app.runUnknown", { ext })); return; }
    terminals.run(command);
  }, [openFiles, activePath, handleSave, toast, config?.terminalShell]);

  // The file tree's menu: the path to the clipboard (as the system writes it), the file in the
  // system's file manager, or in its own program.
  const copyPath = useCallback(async (path, relative) => {
    const root = rootRef.current ?? "";
    let text = relative ? path : `${root.replace(/\/$/, "")}/${path}`;
    if (!relative && (/^[A-Za-z]:\//.test(root) || root.startsWith("//"))) text = text.replace(/\//g, "\\");
    try {
      await navigator.clipboard.writeText(text);
      toast.success(t("app.copied", { text }));
    } catch {
      toast.error(t("app.copyFailed"));
    }
  }, [toast]);
  const openExternalPath = useCallback(async (path, reveal = false) => {
    const res = await fetch("/api/fs/open-external", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path, reveal }),
    });
    if (!res.ok) toast.error((await res.json().catch(() => ({}))).detail ?? t("app.openExternalFailed"));
  }, [toast]);

  // The tabs of a group in the order the row shows them: the pinned ones first.
  const orderedPaths = (g) => [...g.paths.filter((p) => g.pinned.includes(p)), ...g.paths.filter((p) => !g.pinned.includes(p))];

  // Activate the previous/next tab of the active group (wraps around).
  const cycleTab = useCallback((dir) => {
    const g = activeGroup;
    const order = orderedPaths(g);
    if (order.length < 2) return;
    const idx = order.indexOf(g.activePath);
    const editing = activeCodeMirror()?.hasFocus();
    setActivePath(order[(idx + dir + order.length) % order.length]);
    if (editing) queueMicrotask(() => activeCodeMirror()?.focus());
  }, [activeGroup, setActivePath]);

  // Take `paths` out of a group (the active one by default); a file no group shows anymore
  // leaves openFiles; a group left empty goes, when it isn't the last one.
  const removeTabs = useCallback((paths, groupId = activeGroupRef.current) => {
    setGroups((gs) => {
      let next = gs.map((g) => {
        if (g.id !== groupId) return g;
        const order = orderedPaths(g);
        const left = order.filter((p) => !paths.includes(p));
        let activePath = g.activePath;
        if (paths.includes(activePath)) {
          const idx = order.indexOf(activePath);
          activePath = order.slice(idx + 1).find((p) => !paths.includes(p)) ?? order.slice(0, idx).reverse().find((p) => !paths.includes(p)) ?? null;
        }
        return { ...g, paths: g.paths.filter((p) => left.includes(p)), pinned: g.pinned.filter((p) => left.includes(p)), activePath };
      });
      if (next.length > 1) {
        const emptied = next.find((g) => g.id === groupId && g.paths.length === 0);
        if (emptied) {
          next = next.filter((g) => g !== emptied);
          if (activeGroupRef.current === groupId) setActiveGroupId(next[0].id);
        }
      }
      const shown = new Set(next.flatMap((g) => g.paths));
      setOpenFiles((files) => files.filter((f) => shown.has(f.path)));
      return next;
    });
  }, []);

  // Close tabs, asking first for each file with unsaved changes that no other group keeps,
  // then the plugins (registerCloseGuard).
  const closeTabs = useCallback(async (paths, groupId = activeGroupRef.current) => {
    const elsewhere = new Set(groups.filter((g) => g.id !== groupId).flatMap((g) => g.paths));
    const closing = [];
    for (const path of paths) {
      const file = openFiles.find((f) => f.path === path);
      if (file && !elsewhere.has(path) && file.content !== file.originalContent) {
        if (!(await confirm(t("app.discardChanges", { path })))) continue;
      }
      closing.push(path);
    }
    const leaving = openFiles.filter((f) => closing.includes(f.path) && !elsewhere.has(f.path));
    if (leaving.length && !(await mayClose(leaving))) return;
    if (closing.length) removeTabs(closing, groupId);
  }, [groups, openFiles, confirm, removeTabs]);
  const closeTab = useCallback((path, groupId) => closeTabs([path], groupId), [closeTabs]);

  const forgetPathAndDescendants = useCallback((path) => {
    const gone = (p) => p === path || p.startsWith(`${path}/`);
    setOpenFiles((files) => files.filter((f) => !gone(f.path)));
    setGroups((gs) => gs.map((g) => {
      const paths = g.paths.filter((p) => !gone(p));
      return { ...g, paths, pinned: g.pinned.filter((p) => !gone(p)), activePath: gone(g.activePath ?? "") ? paths[paths.length - 1] ?? null : g.activePath };
    }));
  }, []);

  // The split editor: `path` in a new group to the right of the active one (or in the next
  // one when it exists). Ctrl+\ splits the active file.
  const splitRight = useCallback((path = activeGroup.activePath) => {
    if (!path) return;
    setGroups((gs) => {
      const at = gs.findIndex((g) => g.id === activeGroupRef.current);
      const id = Math.max(0, ...gs.map((g) => g.id)) + 1;
      const next = [...gs];
      next.splice(at + 1, 0, { id, paths: [path], activePath: path, pinned: [] });
      queueMicrotask(() => setActiveGroupId(id));
      return next;
    });
  }, [activeGroup.activePath]);

  const closeGroup = useCallback((groupId = activeGroupRef.current) => {
    const g = groups.find((x) => x.id === groupId);
    if (!g) return;
    if (groups.length === 1) { closeTabs(g.paths, groupId); return; }
    closeTabs(g.paths, groupId).then(() => setGroups((gs) => (gs.length > 1 ? gs.filter((x) => !(x.id === groupId && x.paths.length === 0)) : gs)));
  }, [groups, closeTabs]);

  // A tab dropped on a group's row at `index` (its order shown), coming from any group.
  const moveTab = useCallback((path, fromId, toId, index) => {
    setGroups((gs) => {
      const from = gs.find((g) => g.id === fromId);
      const to = gs.find((g) => g.id === toId);
      if (!from || !to) return gs;
      const pinned = from.pinned.includes(path);
      let next = gs.map((g) => {
        if (g.id === fromId && fromId !== toId) {
          const paths = g.paths.filter((p) => p !== path);
          return { ...g, paths, pinned: g.pinned.filter((p) => p !== path), activePath: g.activePath === path ? paths[paths.length - 1] ?? null : g.activePath };
        }
        return g;
      });
      next = next.map((g) => {
        if (g.id !== toId) return g;
        const order = orderedPaths(g).filter((p) => p !== path);
        const pins = g.pinned.filter((p) => p !== path);
        // a pinned tab stays among the pinned ones, the others after them
        const firstFree = order.findIndex((p) => !pins.includes(p));
        const limitLow = pinned ? 0 : (firstFree === -1 ? order.length : firstFree);
        const limitHigh = pinned ? (firstFree === -1 ? order.length : firstFree) : order.length;
        const at = Math.min(Math.max(index, limitLow), limitHigh);
        order.splice(at, 0, path);
        return { ...g, paths: order, pinned: pinned ? [...pins, path] : pins, activePath: path };
      });
      if (fromId !== toId) next = next.length > 1 ? next.filter((g) => g.paths.length || g.id === toId) : next;
      queueMicrotask(() => setActiveGroupId(toId));
      return next;
    });
  }, []);

  const pinTab = useCallback((path, pinned, groupId = activeGroupRef.current) => {
    setGroups((gs) => gs.map((g) => (g.id !== groupId ? g
      : { ...g, pinned: pinned ? [...new Set([...g.pinned, path])] : g.pinned.filter((p) => p !== path) })));
  }, []);

  const createEntry = useCallback(async (parentPath, type) => {
    const name = await prompt(t(type === "dir" ? "app.newFolderName" : "app.newFileName"));
    if (!name) return;
    const path = parentPath ? `${parentPath}/${name}` : name;
    const res = await fetch("/api/fs/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path, type }),
    });
    if (!res.ok) { toast.error((await res.json()).detail ?? t("app.createFailed")); return; }
    await loadTree();
    if (type === "file") openFileByPath(path);
    else revealPath(`${path}/`); // expand the chain down to (and including) the new folder
  }, [prompt, toast, loadTree, openFileByPath, revealPath]);

  // Keep any affected open tabs (and recents) pointing at the new path after a
  // rename/move — and recompute language from the new extension (this is how
  // renaming e.g. "script" to "script.py" makes the editor pick up Python mode).
  const remapOpenPaths = useCallback((oldPath, newPath) => {
    const remapOne = (p) => (p === oldPath ? newPath : p?.startsWith(`${oldPath}/`) ? newPath + p.slice(oldPath.length) : p);
    setOpenFiles((files) => files.map((f) => {
      if (f.path !== oldPath && !f.path.startsWith(`${oldPath}/`)) return f;
      const nextPath = remapOne(f.path);
      return { ...f, path: nextPath, language: languageForPath(nextPath) };
    }));
    setGroups((gs) => gs.map((g) => ({
      ...g, paths: g.paths.map(remapOne), pinned: g.pinned.map(remapOne), activePath: remapOne(g.activePath),
    })));
    setBlamePaths((paths) => new Set([...paths].map(remapOne)));
    setRecentPaths((r) => r.map(remapOne));
  }, []);

  const requestRename = useCallback(async (path, newPath) => {
    const res = await fetch(`/api/fs/rename?path=${encodeURIComponent(path)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ newPath }),
    });
    if (!res.ok) {
      toast.error((await res.json()).detail ?? t("app.moveFailed"));
      return false;
    }
    remapOpenPaths(path, newPath); // before the disk is looked at again: the old name is gone there
    await loadTree();
    return true;
  }, [toast, loadTree, remapOpenPaths]);

  const renameEntry = useCallback(async (path, isDir) => {
    const oldName = path.split("/").pop();
    const newName = await prompt(t("app.newName"), oldName);
    if (!newName || newName === oldName) return;
    const parent = path.split("/").slice(0, -1).join("/");
    const newPath = parent ? `${parent}/${newName}` : newName;
    if (await requestRename(path, newPath)) toast.success(t("app.renamed", { path: newPath }));
  }, [prompt, toast, requestRename]);

  // Drag & drop in the file tree: move an entry into another folder ("" = root).
  const moveEntry = useCallback(async (path, destDir) => {
    const name = path.split("/").pop();
    const newPath = destDir ? `${destDir}/${name}` : name;
    if (newPath === path) return;
    if (await requestRename(path, newPath)) {
      revealPath(newPath);
      toast.success(destDir ? t("app.moved", { path: destDir }) : t("app.movedToRoot"));
    }
  }, [requestRename, revealPath, toast]);

  const deleteEntry = useCallback(async (path, isDir, isLink = false) => {
    const ok = await confirm(t(isLink ? "app.deleteLink" : isDir ? "app.deleteFolder" : "app.deleteFile", { path }));
    if (!ok) return;
    const res = await fetch(`/api/fs/file?path=${encodeURIComponent(path)}`, { method: "DELETE" });
    if (!res.ok) { toast.error((await res.json().catch(() => ({}))).detail ?? t("app.deleteFailed")); return; }
    await loadTree();
    forgetPathAndDescendants(path);
    toast.success(t("app.deleted", { path }));
  }, [confirm, toast, loadTree, forgetPathAndDescendants]);

  // A link to a folder in the tree: where it leads — that folder, open in the tree, when it is in
  // the open one.
  const openLink = useCallback((node) => {
    if (node.target == null) { toast.info(t("app.linkOutside", { path: node.id })); return; }
    if (node.target) revealPath(`${node.target}/`);
    toast.info(t("app.linkTo", { path: node.id, target: node.target || "/" }));
  }, [toast, revealPath]);

  // A PDF, Word or Excel file in the tree → its own program prints it (Windows' "print" verb).
  const printFile = useCallback(async (path) => {
    const res = await fetch("/api/fs/print-file", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { toast.error(data.detail ?? t("print.failed")); return; }
    if (data.opened) toast.info(t("print.openedInstead", { path }));
    else toast.success(t("print.sent", { path }));
  }, [toast]);

  const toggleTerminal = useCallback(() => {
    if (limits.terminal) return;
    setTerminalMounted(true);
    setTerminalOpen((v) => !v);
  }, [limits.terminal]);
  useEffect(() => { if (limits.terminal) setTerminalOpen(false); }, [limits.terminal]); // closed while it was open

  // the assistants' column: the top bar's button, the palette, the View menu and a key
  const toggleAssistant = useCallback(() => setAssistantVisible(!assistantOpen), [assistantOpen]);

  const openSearch = useCallback(() => {
    setSidebarView("search");
    setSearchFocusTick((t) => t + 1);
  }, []);

  const openGit = useCallback(() => setSidebarView("git"), []);
  // The blame column's click: the Git panel, open on that commit.
  const openCommitInGit = useCallback((hash) => { setSidebarView("git"); setFocusCommit({ hash, tick: Date.now() }); }, []);
  const toggleBlame = useCallback((path) => {
    if (!path) return;
    setBlamePaths((cur) => { const next = new Set(cur); if (next.has(path)) next.delete(path); else next.add(path); return next; });
  }, []);
  // the files git lists as conflicted (the editor's bar offers "mark resolved" on them)
  const gitConflicts = useMemo(() => new Set(gitStatus?.conflictPaths ?? []), [gitStatus?.conflictPaths]);

  // FluxaWay's useState setters get a NEW identity every render — passing one
  // straight as a prop that lands in a child's effect deps re-runs the effect
  // per render (with a fetch inside, that's an infinite request loop). Wrap
  // the setters we hand to children in stable callbacks.
  const handleGitStatus = useCallback((s) => setGitStatus(s), []);
  const handleCursorChange = useCallback((c) => setCursor(c), []);

  const openSearchResult = useCallback((path, line, col) => {
    openFileByPath(path);
    setJumpTo({ path, line, col, tick: Date.now() });
  }, [openFileByPath]);

  const openWorkspaceFolder = useCallback(async (folderPath) => {
    const dirty = openFiles.some((f) => f.content !== f.originalContent);
    if (dirty && !(await confirm(t("app.switchFolderDiscard")))) return;
    if (!(await mayClose(openFiles))) return;
    try {
      const res = await fetch("/api/config", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ workspaceRoot: folderPath }),
      });
      const saved = await res.json();
      if (!res.ok) throw new Error(saved.detail ?? t("app.openFolderFailed"));
      setOpenFiles([]);
      setGroups([{ id: 1, paths: [], activePath: null, pinned: [] }]);
      setActiveGroupId(1);
      setJump(null);
      setConfig(saved);
      setFolderPickerOpen(false);
      toast.success(t("app.folderOpened", { path: saved.workspaceRoot }));
    } catch (err) {
      toast.error(err.message);
    }
  }, [openFiles, confirm, toast]);

  // The window's shortcuts (keybindings.js: the defaults, Settings → Shortcuts the user's).
  // Ctrl+N and Ctrl+W are the browser's, so "new file" is Ctrl+Alt+N and "close tab" Alt+W;
  // Ctrl+1…9 (the editor groups) stay fixed. The commands run by the palette's handlers.
  const bindings = useMemo(() => resolveBindings(config?.keybindings), [config?.keybindings]);
  const commandsRef = useRef({}); // id → handler, set below from actionCommands
  useEffect(() => {
    const handler = (e) => {
      const chord = chordOf(e);
      if (!chord) return;
      if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && /^[1-9]$/.test(e.key)) {
        const g = groups[Number(e.key) - 1];
        if (g) { e.preventDefault(); setActiveGroupId(g.id); }
        return;
      }
      const id = bindings.byChord[chord];
      const run = id && commandsRef.current[id];
      if (!run) return;
      e.preventDefault();
      run();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [bindings, groups]);

  // Warn on tab/window close if there's unsaved work.
  useEffect(() => {
    const hasDirty = openFiles.some((f) => f.content !== f.originalContent);
    const handler = (e) => {
      if (!hasDirty) return;
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [openFiles]);

  const filePaths = useMemo(() => (tree ? flattenFiles(tree) : []), [tree]);

  // hint: the key the command has now (keybindings.js); the palette shows it, the handler
  // above runs the command when it is pressed
  const actionCommands = useMemo(() => [
    { id: "goto-file", label: tr.t("cmd.gotoFile"), section: tr.t("cmd.section.navigation"), keywords: ["file", "abrir", "open"], onSelect: () => queueMicrotask(() => setPaletteMode("files")) },
    { id: "search-project", label: tr.t("cmd.searchProject"), section: tr.t("cmd.section.navigation"), keywords: ["find", "grep", "procurar"], onSelect: openSearch },
    { id: "git-panel", label: tr.t("cmd.gitPanel"), section: tr.t("cmd.section.navigation"), keywords: ["commit", "diff", "stage"], onSelect: openGit },
    { id: "git-blame", label: tr.t("cmd.gitBlame"), section: tr.t("cmd.section.view"), keywords: ["blame", "git", "autor", "author", "annotate"], onSelect: () => toggleBlame(activePath) },
    { id: "git-clone", label: tr.t("cmd.gitClone"), section: tr.t("cmd.section.files"), keywords: ["clone", "git", "clonar", "repositório", "repository"], onSelect: () => setCloneOpen(true) },
    { id: "goto-symbol", label: tr.t("cmd.gotoSymbol"), section: tr.t("cmd.section.navigation"), keywords: ["symbol", "função", "function", "class", "outline"], onSelect: () => queueMicrotask(openSymbols) },
    { id: "new-file", label: tr.t("cmd.newFile"), section: tr.t("cmd.section.files"), keywords: ["create"], onSelect: () => createEntry("", "file") },
    { id: "new-folder", label: tr.t("cmd.newFolder"), section: tr.t("cmd.section.files"), keywords: ["dir", "diretório"], onSelect: () => createEntry("", "dir") },
    { id: "print", label: tr.t("cmd.print"), section: tr.t("cmd.section.files"), keywords: ["print", "imprimir", "impressora", "pdf"], onSelect: () => printRef.current() },
    { id: "format", label: tr.t("cmd.format"), section: tr.t("cmd.section.files"), keywords: ["format", "sql", "python", "prettier", "indentar"], onSelect: formatDocument },
    { id: "save", label: tr.t("cmd.save"), section: tr.t("cmd.section.files"), onSelect: () => activePath && handleSave(activePath) },
    { id: "save-all", label: tr.t("cmd.saveAll"), section: tr.t("cmd.section.files"), keywords: ["save all"], onSelect: handleSaveAll },
    { id: "close-tab", label: tr.t("cmd.closeTab"), section: tr.t("cmd.section.files"), keywords: ["close"], onSelect: () => activePath && closeTab(activePath) },
    { id: "next-tab", label: tr.t("cmd.nextTab"), section: tr.t("cmd.section.view"), keywords: ["tab", "aba"], onSelect: () => cycleTab(1) },
    { id: "prev-tab", label: tr.t("cmd.prevTab"), section: tr.t("cmd.section.view"), keywords: ["tab", "aba"], onSelect: () => cycleTab(-1) },
    { id: "split", label: tr.t("cmd.split"), section: tr.t("cmd.section.view"), keywords: ["split", "dividir", "lado a lado"], onSelect: () => splitRight() },
    { id: "close-group", label: tr.t("cmd.closeGroup"), section: tr.t("cmd.section.view"), keywords: ["split", "grupo"], onSelect: () => closeGroup() },
    { id: "terminal", label: tr.t("cmd.terminal"), section: tr.t("cmd.section.view"), keywords: ["shell", "console"], onSelect: toggleTerminal },
    { id: "assistant", label: tr.t("cmd.assistant"), section: tr.t("cmd.section.view"), keywords: ["chat", "claude", "codex", "lm studio", "ia", "ai", "assistente", "painel", "panel"], onSelect: toggleAssistant },
    { id: "new-terminal", label: tr.t("cmd.newTerminal"), section: tr.t("cmd.section.view"), keywords: ["shell", "console", "terminal"], onSelect: () => { terminals.requestOpen?.(); queueMicrotask(() => terminals.newSession()); } },
    { id: "run-file", label: tr.t("cmd.runFile"), section: tr.t("cmd.section.files"), keywords: ["run", "executar", "rodar", "python"], onSelect: runFile },
    { id: "refresh", label: tr.t("cmd.refreshTree"), section: tr.t("cmd.section.view"), keywords: ["reload", "tree"], onSelect: loadTree },
    { id: "settings", label: tr.t("cmd.settings"), section: tr.t("cmd.section.view"), keywords: ["config", "preferences", "tema", "theme", "idioma", "language"], onSelect: () => setSettingsSection("general") },
    { id: "shortcuts", label: tr.t("cmd.shortcuts"), section: tr.t("cmd.section.view"), keywords: ["atalhos", "teclas", "keys", "keyboard"], onSelect: () => setSettingsSection("shortcuts") },
    { id: "extensions", label: tr.t("cmd.extensions"), section: tr.t("cmd.section.view"), keywords: ["plugins", "extensions", "instalar"], onSelect: () => setSettingsSection("extensions") },
    { id: "about", label: tr.t("cmd.about"), section: tr.t("cmd.section.view"), keywords: ["versão", "version", "sobre", "about"], onSelect: () => setAboutOpen(true) },
  ].filter((c) => !(limits.terminal && ["terminal", "new-terminal", "run-file"].includes(c.id))
    && !(limits.folder && c.id === "git-clone"))
    .map((c) => ({ ...c, hint: keyLabel(bindings.byId[c.id]) || undefined })),
  [tr, bindings, limits, activePath, createEntry, handleSave, handleSaveAll, closeTab, cycleTab, toggleTerminal, toggleAssistant, loadTree, openSearch, openGit, formatDocument, openSymbols, splitRight, closeGroup, runFile, toggleBlame]);
  commandsRef.current = {
    ...Object.fromEntries(actionCommands.map((c) => [c.id, c.onSelect])),
    "command-palette": () => setPaletteMode("commands"),
  };

  // What plugins see as ctx.app — refreshed on every render (see plugins.js).
  const servicesRef = useRef(null);
  const printRef = useRef(() => {}); // Print… — set on every render, below

  if (!config) return h("div", { className: "ce-loading" }, tr.t("app.loading"));

  const files = openFiles.map((f) => ({ ...f, dirty: f.content !== f.originalContent }));
  const activeFile = files.find((f) => f.path === activePath) ?? null;

  const services = {
    workspaceRoot: config.workspaceRoot,
    openFiles: files,
    activeFile,
    openFile: openFileByPath,
    // open a file at a passage (selected) or a Markdown line; extra: hints for the file's
    // editor (Documentos: note — open the passage's comment)
    openAt: (path, { line = 1, text = null, ...extra } = {}) => {
      openFileByPath(path);
      setJumpTo({ ...extra, path, line, text, tick: Date.now() });
    },
    setView: handleViewChange,
    saveAll: handleSaveAll,
    refreshTree: loadTree,
    reloadFromDisk,
    showSidebar: setSidebarView,
    // the plugin whose sidebar tab is open (its prompts come first in Claude Code's panel), or null
    sidebarPlugin: contributions.sidebarViews.find((v) => v.id === sidebarView)?.plugin ?? null,
    // every file of the open folder (paths, as the tree lists them) — what an assistant's @ offers
    files: filePaths,
    // the code editor's selection, as an assistant takes it along: { start, end, text } (lines) — or null
    selection: cursor?.selection ?? null,
    // the right-hand column on an assistant ("<plugin>:<id>")
    showAssistant: (id) => { setAssistant(id); setAssistantVisible(true); },
    // Settings at a section: "general", "editor"… or a plugin's ("<plugin>:<id>")
    openSettings: (section = "general") => setSettingsSection(section),
    closeSettings: () => setSettingsSection(null),
    // print.page({ title, body, css, links }) / print.url(url, { ready }) — see print.js
    print: { page: printPage, url: printUrl },
    openExternal: async (path) => {
      const res = await fetch("/api/fs/open-external", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ path }),
      });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? t("app.openExternalFailed"));
    },
    toast,
    prompt,
    confirm,
    choose,
    t,
    // the code editor of the open file (null/false when it isn't showing one)
    editorState: codeEditorState,
    editorSelect: codeEditorSelect,
    editorInsert, // or a plugin's own editor, when that is what shows (registerEditor's insertRef)
  };
  servicesRef.current = services;
  setServices(services);

  const visible = (fn, ...args) => { try { return !!fn?.(...args); } catch (err) { console.error(err); return false; } };
  // What the plugins add for a file: its editor, header buttons, panels, code additions…
  const pluginsFor = (file) => ({
    custom: file ? editorFor(file, services) : null,
    headerActions: file ? contributions.headerActions.filter((a) => visible(a.visible, file, services)) : [],
    editorPanels: file ? contributions.editorPanels.filter((p) => visible(p.visible, file, services)) : [],
    codeExtensions: file ? contributions.codeEditorExtensions.filter((x) => visible(x.match, file, services)) : [],
    formatter: file ? contributions.formatters.find((f) => visible(f.match, file, services)) : null,
    codeMenus: file ? contributions.codeEditorMenus.filter((m) => visible(m.match, file, services)) : [],
  });
  const { custom, formatter } = pluginsFor(activeFile);
  const inCustomEditor = !!activeFile && showsCustomEditor(activeFile, custom);
  const sidePanels = contributions.sidePanels.filter((p) => visible(p.visible, services));
  // The right-hand column's assistants: the plugins' (registerAssistant — Claude Code, LM Studio…).
  // The one picked stays picked; gone (its plugin off), the first shows.
  const assistants = contributions.assistants.map((a) => ({
    key: `${a.plugin}:${a.id}`, label: text(a.label), render: () => a.render(services),
  }));
  const shownAssistant = assistants.find((a) => a.key === assistant) ?? assistants[0] ?? null;

  // Printing (File → Print…, Ctrl+Alt+P): what's on screen — the code (just the selection
  // when there is one) and what the plugins print for this file (registerPrintable, told which
  // editor shows it). More than one: the user picks.
  const printCode = (file) => {
    const cm = activeCodeMirror();
    const selected = !!cm?.somethingSelected();
    return printPage(codePage({
      path: file.path,
      text: cm ? (selected ? cm.getSelection() : cm.getValue()) : file.content,
      mode: file.language,
      firstLine: selected ? cm.getCursor("from").line + 1 : 1,
      tabSize: config.editorTabSize ?? 4,
    }));
  };
  const printing = (run) => Promise.resolve().then(run).catch((err) => toast.error(err.message || t("print.failed")));
  printRef.current = async () => {
    if (!activeFile || activeFile.kind === "image") { toast.info(t("print.nothing")); return; }
    const view = { custom: inCustomEditor ? `${custom.editor.plugin}:${custom.editor.id}` : null };
    const selected = !inCustomEditor && !!activeCodeMirror()?.somethingSelected();
    const choices = [
      ...contributions.printables.filter((x) => visible(x.match, activeFile, services, view))
        .map((x) => ({ label: text(x.label), run: () => x.print(activeFile, servicesRef.current) })),
      ...(inCustomEditor ? [] : [{ label: t(selected ? "print.codeSelection" : "print.code"), run: () => printCode(activeFile) }]),
    ];
    if (!choices.length) { toast.info(t("print.nothing")); return; }
    const picked = choices.length === 1 ? 0
      : await choose(t("print.which"), choices.map((c, i) => ({ value: i, label: c.label })), t("print.title"));
    if (picked !== null && choices[picked]) await printing(choices[picked].run);
  };
  const commands = [...actionCommands, ...contributions.commands.map((c) => ({
    id: `${c.plugin}:${c.id}`, label: text(c.label), section: text(c.section), hint: c.hint, keywords: c.keywords,
    onSelect: () => c.run(services),
  }))];

  return h("div", { className: "ce-app" },
    vaultLocked && h(VaultGate, { key: "vault-gate", toast }),
    !vaultLocked && serversOffer && h(ServersGate, { key: "servers-gate", offer: serversOffer }),
    h(TopBar, {
      workspaceRoot: config.workspaceRoot,
      assistantOpen, onToggleAssistant: toggleAssistant,
      assistantName: shownAssistant?.label, onAssistantAsks: (message) => toast.info(message),
      terminalOpen,
      onToggleTerminal: limits.terminal ? null : toggleTerminal,
      onOpenSettings: () => setSettingsSection("general"),
      menuActions: {
        hasActiveFile: !!activePath,
        onNewFile: () => createEntry("", "file"),
        onNewFolder: () => createEntry("", "dir"),
        onOpenFolder: limits.folder ? null : () => setFolderPickerOpen(true),
        onOpenFile: () => setPaletteMode("files"),
        onSave: () => activePath && handleSave(activePath),
        onSaveAll: handleSaveAll,
        onCloseTab: () => activePath && closeTab(activePath),
        onPrint: () => printRef.current(),
        onSettings: () => setSettingsSection("general"),
        onToggleTerminal: limits.terminal ? null : toggleTerminal,
        onToggleAssistant: toggleAssistant,
        onCommandPalette: () => setPaletteMode("commands"),
        onRefreshTree: loadTree,
        onSearchProject: openSearch,
        onExtensions: () => setSettingsSection("extensions"),
        onGotoSymbol: openSymbols,
        onSplit: () => splitRight(),
        onAbout: () => setAboutOpen(true),
      },
    }),
    h("div", { className: "ce-body", style: { "--ce-sidebar-w": `${sidebarW}px`, "--ce-chat-w": assistantOpen ? `${chatW}px` : "0px" } },
      h("aside", { className: "ce-sidebar" },
        h("div", { className: "ce-sidebar-tabs" },
          h("button", {
            type: "button",
            className: `ce-sidebar-tab${sidebarView === "files" ? " ce-sidebar-tab-active" : ""}`,
            title: tr.t("sidebar.filesTitle"),
            onClick: () => setSidebarView("files"),
          }, h("i", { className: "bi bi-files" }), h("span", { className: "ce-sidebar-tab-label" }, tr.t("sidebar.files"))),
          h("button", {
            type: "button",
            className: `ce-sidebar-tab${sidebarView === "search" ? " ce-sidebar-tab-active" : ""}`,
            title: tr.t("sidebar.searchTitle"),
            onClick: openSearch,
          }, h("i", { className: "bi bi-search" }), h("span", { className: "ce-sidebar-tab-label" }, tr.t("sidebar.search"))),
          h("button", {
            type: "button",
            className: `ce-sidebar-tab${sidebarView === "git" ? " ce-sidebar-tab-active" : ""}`,
            title: tr.t("sidebar.gitTitle"),
            onClick: openGit,
          },
            h("i", { className: "bi bi-git" }), h("span", { className: "ce-sidebar-tab-label" }, tr.t("sidebar.git")),
            gitStatus?.isRepo && gitStatus.files.length > 0
              && h("span", { className: "ce-sidebar-tab-count" }, gitStatus.files.length),
          ),
          contributions.sidebarViews.map((v) => h("button", {
            key: `plugin:${v.id}`,
            type: "button",
            className: `ce-sidebar-tab${sidebarView === v.id ? " ce-sidebar-tab-active" : ""}`,
            title: text(v.title ?? v.label),
            onClick: () => setSidebarView(v.id),
          }, h("i", { className: `bi bi-${v.icon ?? "puzzle"}` }), h("span", { className: "ce-sidebar-tab-label" }, text(v.label)))),
        ),
        // Both views stay mounted (hidden via CSS) so search results and tree
        // scroll survive switching — and the component structure stays stable.
        h("div", { className: "ce-sidebar-view", style: sidebarView === "files" ? undefined : "display: none" },
          h(FileTree, {
            rootName: config.workspaceRoot ? config.workspaceRoot.split("/").filter(Boolean).pop() : "",
            tree,
            selectedPath: activePath,
            expanded: expandedIds,
            onExpandedChange: setExpandedIds,
            onSelect: openFileByPath,
            onRefresh: loadTree,
            onCreateFile: (parentPath) => createEntry(parentPath, "file"),
            onCreateFolder: (parentPath) => createEntry(parentPath, "dir"),
            onRename: renameEntry,
            onDelete: deleteEntry,
            onMove: moveEntry,
            onPrint: printFile,
            onCopyPath: copyPath,
            onReveal: (path) => openExternalPath(path, true),
            onOpenExternal: (path) => openExternalPath(path, false),
            onOpenLink: openLink,
            gitFiles: gitStatus?.isRepo ? gitStatus.files : null,
          }),
        ),
        h("div", { className: "ce-sidebar-view", style: sidebarView === "search" ? undefined : "display: none" },
          h(SearchPanel, {
            key: config.workspaceRoot,
            active: sidebarView === "search",
            focusTick: searchFocusTick,
            onOpenResult: openSearchResult,
          }),
        ),
        h("div", { className: "ce-sidebar-view", style: sidebarView === "git" ? undefined : "display: none" },
          h(GitPanel, {
            active: sidebarView === "git",
            refreshTick: gitTick,
            workspaceRoot: config.workspaceRoot,
            onStatusChange: handleGitStatus,
            onOpenFile: openFileByPath,
            onFilesChanged: loadTree,
            onClone: limits.folder ? undefined : () => setCloneOpen(true),
            focusCommit,
            toast,
          }),
        ),
        contributions.sidebarViews.map((v) => h("div", {
          key: `plugin:${v.id}`,
          className: "ce-sidebar-view",
          style: sidebarView === v.id ? undefined : "display: none",
        }, v.render(services))),
        h(ResizeHandle, { axis: "x", onDelta: (d) => setSidebarW((w) => clamp(w + d, 160, 520)) }),
      ),
      h("main", { className: "ce-main" },
        h("div", { className: "ce-editor-region" },
          h("div", { className: "ce-editor-col" },
            h("div", { className: "ce-editor-groups" },
              groups.map((g) => {
                const groupFiles = orderedPaths(g).map((p) => files.find((f) => f.path === p)).filter(Boolean);
                const file = groupFiles.find((f) => f.path === g.activePath) ?? null;
                const isActive = g.id === activeGroupId;
                const forFile = pluginsFor(file);
                const groupCustom = forFile.custom;
                return h("div", {
                  key: `group:${g.id}`,
                  className: `ce-editor-group${isActive ? " ce-editor-group-active" : ""}`,
                  // the one being clicked or typed in (FluxaWay has no capture handlers: "focusin" bubbles)
                  onMouseDown: () => { if (!isActive) setActiveGroupId(g.id); },
                  onFocusIn: () => { if (!isActive) setActiveGroupId(g.id); },
                },
                  h(EditorPane, {
                    key: g.id,
                    files: groupFiles, activePath: g.activePath,
                    onBrowseExtensions: config.workspaceRoot && pluginsLoaded && !plugins.length && !limits.install
                      ? () => setSettingsSection("extensions") : null,
                    onSelect: (path) => { setActiveGroupId(g.id); setGroups((gs) => gs.map((x) => (x.id === g.id ? { ...x, activePath: path } : x))); },
                    onClose: (path) => closeTab(path, g.id),
                    onChange: handleEditorChange,
                    onSave: handleSave,
                    onFormat: formatDocument,
                    onPrint: () => printing(() => printCode(file)),
                    canFormat: !!forFile.formatter,
                    formatsSelection: !!forFile.formatter?.selection,
                    savingPath,
                    onLanguageChange: handleLanguageChange,
                    onCursorChange: isActive ? handleCursorChange : null,
                    editorOptions: {
                      fontSize: config.editorFontSize, tabSize: config.editorTabSize, wordWrap: config.editorWordWrap,
                      rulers: config.editorRulers, activeLine: config.editorActiveLine, trailingSpace: config.editorTrailingSpace,
                      codeTheme: config.editorCodeTheme,
                    },
                    jumpTo: jumpTo?.group === g.id ? jumpTo : null,
                    custom: groupCustom,
                    inCustomEditor: !!file && showsCustomEditor(file, groupCustom),
                    onViewChange: handleViewChange,
                    headerActions: forFile.headerActions.map((a) => ({
                      id: `${a.plugin}:${a.id}`, label: text(a.label), icon: a.icon, title: text(a.title),
                      active: visible(a.active, file, services), onClick: () => a.run(file, services),
                    })),
                    panels: forFile.editorPanels.map((p) => ({
                      id: `${p.plugin}:${p.id}`, height: p.height, minHeight: p.minHeight,
                      render: () => p.render(file, services),
                    })),
                    codeExtensions: [
                      // the blame column, again after each save (the mtime is in the id)
                      ...(file && blamePaths.has(file.path) ? [{
                        id: `core:blame:${file.mtime ?? 0}`,
                        attach: (cm) => installBlame(cm, { path: file.path, onOpenCommit: openCommitInGit, onError: (m) => toast.error(m) }),
                      }] : []),
                      ...forFile.codeExtensions.map((x) => ({
                        id: `${x.plugin}:${x.id}`, attach: (cm) => x.attach(cm, file, servicesRef.current),
                      })),
                    ],
                    codeMenus: [
                      ...(file && gitStatus?.isRepo ? [{
                        id: "core:git",
                        items: () => [{ label: tr.t("cmd.gitBlame"), icon: "person-lines-fill", onClick: () => toggleBlame(file.path) }],
                      }] : []),
                      ...forFile.codeMenus.map((m) => ({
                        id: `${m.plugin}:${m.id}`, items: () => m.items(file, servicesRef.current) ?? [],
                      })),
                    ],
                    gitConflicts,
                    onResolveConflict: resolveConflict,
                    services,
                    prompt,
                    toast,
                    tabs: {
                      active: isActive, groupId: g.id, pinned: g.pinned, canSplit: !!g.activePath, canCloseGroup: groups.length > 1,
                      onCloseOthers: (path) => closeTabs(orderedPaths(g).filter((p) => p !== path && !g.pinned.includes(p)), g.id),
                      onCloseRight: (path) => { const o = orderedPaths(g); closeTabs(o.slice(o.indexOf(path) + 1).filter((p) => !g.pinned.includes(p)), g.id); },
                      onPin: (path, pinned) => pinTab(path, pinned, g.id),
                      onSplit: (path) => { setActiveGroupId(g.id); activeGroupRef.current = g.id; splitRight(path); },
                      onCloseGroup: () => closeGroup(g.id),
                      onDrop: (path, fromId, index) => moveTab(path, fromId, g.id, index),
                      onCopyPath: (path) => copyPath(path, false),
                    },
                  }));
              }),
            ),
          ),
          sidePanels.map((panel) => {
            const width = sideW[panel.id] ?? panel.width ?? 480;
            return h("div", { key: `plugin:${panel.id}`, className: "ce-side-col", style: { width: `${width}px` } },
              h(ResizeHandle, {
                axis: "x",
                onDelta: (d) => setSideW((m) => ({
                  ...m, [panel.id]: clamp((m[panel.id] ?? panel.width ?? 480) - d, panel.minWidth ?? 280, panel.maxWidth ?? 1100),
                })),
              }),
              panel.render(services));
          }),
        ),
        terminalMounted && h("div", {
          className: `ce-terminal-region${terminalOpen ? "" : " ce-terminal-hidden"}`,
          style: { height: `${terminalH}px` },
        },
          h(ResizeHandle, { axis: "y", onDelta: (d) => setTerminalH((v) => clamp(v - d, 100, 640)) }),
          // key = workspace: switching folders restarts the shell session in
          // the new environment (PowerShell for Windows folders, bash inside
          // the distro for WSL folders) and at the new cwd.
          h(TerminalPanel, {
            key: config.workspaceRoot || "none", visible: terminalOpen, onClose: () => setTerminalOpen(false),
            shell: config.terminalShell, fontSize: config.terminalFontSize,
            isCommandKey: (e) => ["terminal", "new-terminal"].includes(bindings.byChord[chordOf(e)]),
            onShellChange: (terminalShell) => saveConfig({ terminalShell }).catch((err) => toast.error(err.message)),
          }),
        ),
      ),
      h("aside", { className: "ce-chat-sidebar", id: "ce-assistant-panel", style: assistantOpen ? undefined : "display: none" },
        h(ResizeHandle, { axis: "x", onDelta: (d) => setChatW((w) => clamp(w - d, 260, 1000)) }),
        h("div", { className: "ce-right-view" },
          shownAssistant && h("div", { className: "ce-assistant-switch" },
            assistants.map((a) => h("button", {
              key: a.key, type: "button", className: a === shownAssistant ? "is-active" : "",
              onClick: () => setAssistant(a.key),
            }, a.label))),
          shownAssistant
            ? shownAssistant.render()
            : pluginsLoaded && h("div", { className: "ce-assistant-none" },
                h("p", null, tr.t("app.noAssistant")),
                h(Button, { variant: "tonal", onClick: () => setSettingsSection("extensions") }, tr.t("settings.section.extensions"))),
        ),
      ),
    ),
    h(StatusBar, {
      file: activeFile,
      cursor: activeFile && !inCustomEditor ? cursor : null,
      words: activeFile?.language === "markdown" ? markdownWords(activeFile.content) : null,
      dirtyCount: files.filter((f) => f.dirty).length,
      onSaveAll: handleSaveAll,
      branch: gitStatus?.isRepo ? gitStatus.branch : null,
      changeCount: gitStatus?.isRepo ? gitStatus.files.length : 0,
      ahead: gitStatus?.isRepo ? gitStatus.ahead ?? 0 : 0,
      behind: gitStatus?.isRepo ? gitStatus.behind ?? 0 : 0,
      operation: gitStatus?.isRepo ? gitStatus.operation ?? null : null,
      onOpenGit: openGit,
      update,
      onOpenUpdate: () => update && openUrl(update.url),
      tabSize: config.editorTabSize,
    }),
    h(SettingsDialog, {
      section: settingsSection,
      onSection: setSettingsSection,
      onClose: () => setSettingsSection(null),
      config,
      onUpdate: saveConfig,
      plugins,
      onPlugins: setPlugins,
      canInstall: !limits.install,
      toast,
      commands: [{ id: "command-palette", label: tr.t("layout.commandPalette") }, ...actionCommands.map(({ id, label }) => ({ id, label }))],
      pluginSections: contributions.settingsSections.map((s) => ({
        id: `${s.plugin}:${s.id}`, icon: s.icon, label: text(s.label), render: () => s.render(services),
      })),
    }),
    h(FolderPicker, {
      open: folderPickerOpen,
      initialPath: config.workspaceRoot,
      recent: config.recentFolders ?? [],
      onClose: () => setFolderPickerOpen(false),
      onPick: openWorkspaceFolder,
    }),
    h(CloneDialog, {
      open: cloneOpen,
      workspaceRoot: config.workspaceRoot,
      onClose: () => setCloneOpen(false),
      onCloned: (path) => { setCloneOpen(false); openWorkspaceFolder(path); },
    }),
    h(AboutDialog, { open: aboutOpen, onClose: () => setAboutOpen(false) }),
    h(QuickOpen, {
      open: paletteMode === "files",
      files: filePaths,
      recent: recentPaths,
      onClose: () => setPaletteMode(null),
      onPick: openFileByPath,
    }),
    h(CommandPalette, {
      open: paletteMode === "commands",
      onClose: () => setPaletteMode(null),
      commands,
      placeholder: tr.t("cmd.placeholder"),
      emptyLabel: tr.t("cmd.empty"),
    }),
    h(CommandPalette, {
      open: paletteMode === "symbols",
      onClose: () => setPaletteMode(null),
      commands: symbols.map((s, i) => ({
        id: `sym-${i}`, label: s.detail && s.kind !== "heading" ? `${s.name}  ·  ${s.detail}` : s.name,
        section: SYMBOL_KINDS.has(s.kind) ? tr.t(`symbol.${s.kind}`) : s.kind, hint: `Ln ${s.line}`, keywords: [s.kind],
        onSelect: () => activePath && setJumpTo({ path: activePath, line: s.line, col: 1, tick: Date.now() }),
      })),
      placeholder: tr.t("cmd.symbolPlaceholder"),
      emptyLabel: tr.t("cmd.noSymbol"),
    }),
    h(Toasts, { toasts, dismiss: toast.dismiss }),
    confirmDialog,
    promptDialog,
    chooseDialog,
    diskDialog,
  );
}

// The language reaches everything below — App's own hooks and dialogs, FluxaWay's
// components included — and a change of language renders it all again.
function Root() {
  return I18n.provide(useLocale(i18n), () => h(App));
}

// Before the server says what to show, the wait: on a machine whose assistants run on a server,
// it asks that one how to sign in first — up to 10 s when it doesn't answer — and the window was
// blank all that time. The language is the system's until the configuration says another.
applyLanguage("auto");
render(() => I18n.provide(useLocale(i18n), () => h("div", { className: "ce-loading" }, t("app.loading"))),
  document.getElementById("app"));

// An editor served to browsers from a company's server (backend/access.py): until this browser
// signs in through the vault there is nothing to show but that — and nothing it would be answered.
const access = await fetch("/api/access").then((r) => r.json()).catch(() => ({ served: false }));
const alone = (screen) => { // the window is that screen, until it is answered
  applyLanguage(access.language ?? "auto"); // the one chosen in the settings, which the page hasn't read yet
  render(() => I18n.provide(useLocale(i18n), screen), document.getElementById("app"));
  if (!access.served) stayInTouch(); // a screen may wait minutes for the person: the page is open
};
if (access.link) alone(() => h(LinkGate, { link: access.link })); // opened by a link: the vault's address in it
else if (access.offer) alone(() => h(ServersGate, { offer: access.offer })); // the servers that vault names
else if (access.choose) alone(() => h(ChooseGate, { choose: access.choose })); // what the person wants of its Portal
else if ((access.served || access.remote) && !access.signedIn) { // or: its assistants run on a server to sign in to
  alone(() => h(AccessSignIn, { access }));
} else {
  signedOutMeans((now) => {
    if (now.offer) window.dispatchEvent(new CustomEvent(OFFER_EVENT, { detail: now.offer }));
    else location.reload(); // the session ended: back to signing in
  });
  stayInTouch(); // the page is open: a plain browser tab keeps the server running (presence.js)
  await keepStorage(); // what the window keeps, back from the server before anything reads it
  render(Root, document.getElementById("app"));
}
