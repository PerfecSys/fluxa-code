import { h, useState, useEffect, useMemo, useRef, useI18n } from "/dist/fluxaway.js";
import { Button, EmptyState, IconButton, Spinner } from "/dist/fluxaway-components.js";
import { FullCodeEditor } from "/dist/fluxaway-editor.js";
import { LANGUAGES } from "../../data.js";
import { text } from "../../plugins.js";
import { ResizeHandle } from "../layout/ResizeHandle.js";
import { CodeEditorMenu } from "./CodeEditorMenu.js";
import { FindWidget } from "./FindWidget.js";
import { FitMenu, menuLabel as label, menuIcon as icon } from "../common/FitMenu.js";
import { ImageView } from "./ImageView.js";
import { FORMATTABLE } from "./formatters.js";
import { enhanceCodeMirror, installFindCommands, setFindOpener } from "./codeEditing.js";
import { installConflicts, hasConflictMarkers } from "./conflicts.js";
import { LINTED, checkSyntax, lintCode } from "./linters.js";
import { usePersistedState } from "../common/usePersistedState.js";

installFindCommands(); // Edit → Buscar / Substituir, and the toolbar's search, open the widget

// The open file's code editor — the one in the active editor group (app.js marks it with
// ce-editor-group-active) — for plugins (services.editorState/Select/Insert in app.js), the
// Edit menu and the commands. CodeMirror 5 keeps its instance on the wrapper's DOM node.
export function activeCodeMirror() {
  return document.querySelector(".ce-editor-group-active .ce-editor-cm .CodeMirror")?.CodeMirror ?? null;
}
const codeMirror = activeCodeMirror;

// This pane's own editor (a pane lives inside its group's element)
const paneCodeMirror = (ref) => ref.current?.querySelector(".ce-editor-cm .CodeMirror")?.CodeMirror ?? null;

// Where the code was scrolled to, as the character at the top and how much of its row had gone
// by. The document keeps the pixels, but with the lines wrapped CodeMirror sizes the ones it
// hasn't drawn by a guess, and guesses again on every refresh() (FluxaWay's, 220 ms after the
// editor mounts and whenever its box changes; ours, when the font or the wrap change): in long
// paragraphs the same pixels were another place, and each switch of tabs moved the text. A share
// of the paragraph's height wasn't enough either: that height can itself be a guess.
function topOf(cm) {
  const top = cm.getDoc().scrollTop;
  const pos = cm.coordsChar({ left: 0, top }, "local");
  return { pos, by: Math.max(0, top - cm.charCoords(pos, "local").top) };
}

// Back to it — twice: the first scroll draws the rows around it, the second goes by their real
// heights. charCoords measures the character's own row.
function scrollBackTo(cm, at) {
  if (!at) return;
  for (let i = 0; i < 2; i++) {
    cm.scrollTo(null, cm.charCoords(cm.clipPos(at.pos), "local").top + at.by);
  }
}

// Measuring needs the editor on screen: hidden (its tab leaving, a panel closed), the rows have
// no size and the character found is any one.
const onScreen = (cm) => cm.getWrapperElement().offsetHeight > 0;

// Where the top is now: the one being gone back to while a tab comes back; else, on screen,
// measured; hidden, the last one noted.
const anchorOf = (cm) => cm.ceBack ?? (onScreen(cm) ? topOf(cm) : cm.ceTop);

// The top as last seen on screen, noted at every scroll: what a tab that leaves takes along.
// And every refresh of this editor keeps it where it was.
function keepTop(cm) {
  cm.on("scroll", () => { if (onScreen(cm)) cm.ceTop = topOf(cm); });
  const refresh = cm.refresh.bind(cm);
  cm.refresh = () => {
    const at = anchorOf(cm);
    refresh();
    if (onScreen(cm)) scrollBackTo(cm, at);
  };
}

// A tab that comes back goes to its top. Right after the mount CodeMirror itself scrolls to the
// document's old pixels (another place, with the rows sized anew), and refreshes follow (ours
// at 60 ms, FluxaWay's at 220 ms): for those 300 ms the saved top is the one that counts —
// unless the person scrolls, types or clicks, or the cursor moves (go to line, a search result).
function comeBackTo(cm, at) {
  if (!at) return;
  cm.ceTop = at;
  cm.ceBack = at;
  const wrapper = cm.getWrapperElement();
  const cursor = cm.getCursor(); // the document coming in signals the cursor too, without moving it
  const moved = () => {
    const now = cm.getCursor();
    if (now.line !== cursor.line || now.ch !== cursor.ch) done();
  };
  const gestures = ["wheel", "keydown", "mousedown", "touchstart"];
  function done() {
    if (cm.ceBack === at) cm.ceBack = null;
    for (const type of gestures) wrapper.removeEventListener(type, done, true);
    cm.off("cursorActivity", moved);
  }
  for (const type of gestures) wrapper.addEventListener(type, done, true);
  cm.on("cursorActivity", moved);
  if (onScreen(cm)) scrollBackTo(cm, at);
  requestAnimationFrame(() => { if (cm.ceBack === at && onScreen(cm)) scrollBackTo(cm, at); });
  setTimeout(done, 300);
}

// { text, cursor, selection: [from, to] | null }, as offsets in text; null without one.
export function codeEditorState() {
  const cm = codeMirror();
  if (!cm) return null;
  const from = cm.indexFromPos(cm.getCursor("from"));
  const to = cm.indexFromPos(cm.getCursor("to"));
  return { text: cm.getValue(), cursor: cm.indexFromPos(cm.getCursor()), selection: from === to ? null : [from, to] };
}

export function codeEditorSelect(from, to = from) {
  const cm = codeMirror();
  if (!cm) return false;
  cm.setSelection(cm.posFromIndex(from), cm.posFromIndex(to));
  cm.scrollIntoView({ from: cm.posFromIndex(from), to: cm.posFromIndex(to) }, 60);
  cm.focus();
  return true;
}

// The active group's plugin editor as insert takes it: the ref it puts its insert(text) → true
// in (registerEditor in plugins.js); null while the code editor is what shows.
let customInsert = null;

// Text where the cursor is, in the editor on screen. false: nothing took it.
export function editorInsert(value) {
  if (customInsert) return customInsert.current?.(value) === true;
  const cm = codeMirror();
  if (!cm) return false;
  cm.replaceSelection(value);
  cm.focus();
  return true;
}

// What FullCodeEditor writes on its own (its toolbar and the answer of "check the syntax"), in
// the interface's language. The snippets' texts are not here: this editor doesn't show them.
const toolbarLabels = (t) => ({
  language: t("editor.bar.language"),
  undo: t("editor.bar.undo"),
  redo: t("editor.bar.redo"),
  autoIndent: t("editor.bar.autoIndent"),
  comment: t("editor.bar.comment"),
  search: t("editor.bar.search"),
  checkSyntax: t("editor.bar.checkSyntax"),
  increaseFont: t("editor.bar.increaseFont"),
  decreaseFont: t("editor.bar.decreaseFont"),
  fullScreen: t("editor.bar.fullScreen"),
  clear: t("editor.bar.clear"),
  clearConfirm: t("editor.bar.clearConfirm"),
  checking: t("editor.bar.checking"),
  noErrors: t("editor.bar.noErrors"),
  errorFound: t("editor.bar.errorFound"),
  checkFailed: t("editor.bar.checkFailed"),
  dismiss: t("editor.bar.dismiss"),
});

// A plugin's panel under the editor (registerEditorPanel): its height is the user's.
function EditorPanel({ panel }) {
  const min = panel.minHeight ?? 90;
  const [height, setHeight] = usePersistedState(`ce-panel-h:${panel.id}`, panel.height ?? 260);
  return h("div", { className: "ce-editor-panel", style: { height: `${height}px` } },
    h(ResizeHandle, { axis: "y", onDelta: (d) => setHeight((v) => Math.min(Math.max(v - d, min), 900)) }),
    panel.render());
}

// The tab row of a group: the pinned tabs first (no close button; the pin shows), then the
// others; a tab drags to another place — or to the other group's row — and the right button
// has close/pin/split. onDrop(path, fromGroupId, index) puts a dragged tab here.
function EditorTabs({ files, activePath, groupId, pinned, canSplit, canCloseGroup, onSelect, onClose, onCloseOthers, onCloseRight, onPin, onSplit, onCloseGroup, onDrop, onCopyPath }) {
  const { t } = useI18n();
  const [menu, setMenu] = useState(null); // { x, y, path }
  const [over, setOver] = useState(null); // { index, after } — where a dragged tab would land
  const rowRef = useRef(null);

  // the index in `files` where a drop at clientX lands (before/after the hovered tab)
  const dropIndex = (e) => {
    const tabs = [...(rowRef.current?.querySelectorAll(".ce-tab") ?? [])];
    for (let i = 0; i < tabs.length; i++) {
      const r = tabs[i].getBoundingClientRect();
      if (e.clientX < r.left + r.width / 2) return i;
    }
    return tabs.length;
  };
  const onDragOver = (e) => {
    if (!e.dataTransfer.types.includes("application/x-ce-tab")) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "move";
    const index = dropIndex(e);
    setOver((cur) => (cur?.index === index ? cur : { index }));
  };
  const onDropHere = (e) => {
    setOver(null);
    let data = null;
    try { data = JSON.parse(e.dataTransfer.getData("application/x-ce-tab")); } catch { return; }
    if (!data?.path) return;
    e.preventDefault();
    onDrop?.(data.path, data.groupId, dropIndex(e));
  };

  const items = (path) => {
    const isPinned = pinned.includes(path);
    const idx = files.findIndex((f) => f.path === path);
    return [
      { key: "close", label: label(t("editor.close"), "Alt+W"), icon: icon("x-lg"), onClick: () => onClose(path) },
      { key: "others", label: label(t("editor.tab.closeOthers")), disabled: files.length < 2, onClick: () => onCloseOthers(path) },
      { key: "right", label: label(t("editor.tab.closeRight")), disabled: idx >= files.length - 1, onClick: () => onCloseRight(path) },
      { key: "d1", divider: true },
      { key: "pin", label: label(isPinned ? t("editor.tab.unpin") : t("editor.tab.pin")), icon: icon(isPinned ? "pin-angle" : "pin-angle-fill"), onClick: () => onPin(path, !isPinned) },
      { key: "split", label: label(t("editor.tab.splitRight"), "Ctrl+\\"), icon: icon("layout-split"), onClick: () => onSplit(path) },
      { key: "d2", divider: true },
      { key: "copy", label: label(t("editor.tab.copyPath")), icon: icon("clipboard"), onClick: () => onCopyPath?.(path) },
    ];
  };

  return h("div", { className: "ce-tabs", ref: rowRef, onDragOver, onDrop: onDropHere, onDragLeave: (e) => { if (!rowRef.current?.contains(e.relatedTarget)) setOver(null); } },
    files.map((f, i) => {
      const isPinned = pinned.includes(f.path);
      return h("div", {
        key: f.path,
        className: `ce-tab${f.path === activePath ? " ce-tab-active" : ""}${isPinned ? " ce-tab-pinned" : ""}${over?.index === i ? " ce-tab-drop-before" : ""}${over?.index === files.length && i === files.length - 1 ? " ce-tab-drop-after" : ""}`,
        title: f.path,
        draggable: true,
        onClick: () => {
          onSelect(f.path);
          queueMicrotask(() => activeCodeMirror()?.focus());
        },
        // Middle click closes the tab (preventDefault stops autoscroll); a pinned one stays.
        onMouseDown: (e) => { if (e.button === 1) { e.preventDefault(); if (!isPinned) onClose(f.path); } },
        onContextMenu: (e) => { e.preventDefault(); onSelect(f.path); setMenu({ x: e.clientX, y: e.clientY, path: f.path }); },
        onDragStart: (e) => {
          e.dataTransfer.setData("application/x-ce-tab", JSON.stringify({ path: f.path, groupId }));
          e.dataTransfer.effectAllowed = "move";
        },
        onDragEnd: () => setOver(null),
      },
        isPinned && h("i", { className: "bi bi-pin-angle-fill ce-tab-pin" }),
        h("span", { className: "ce-tab-label" }, f.path.split("/").pop()),
        f.dirty && h("span", { className: "ce-tab-dirty" }, "●"),
        !isPinned && h("button", {
          type: "button",
          className: "ce-tab-close",
          title: t("editor.close"),
          onClick: (e) => { e.stopPropagation(); onClose(f.path); },
        }, "×"),
      );
    }),
    h("div", { key: "tools", className: "ce-tabs-tools" },
      canSplit && h("button", { type: "button", className: "ce-tabs-tool", title: t("editor.tab.splitTitle"), onClick: () => onSplit(activePath) },
        h("i", { className: "bi bi-layout-split" })),
      canCloseGroup && h("button", { type: "button", className: "ce-tabs-tool", title: t("editor.tab.closeGroup"), onClick: onCloseGroup },
        h("i", { className: "bi bi-x-lg" })),
    ),
    h(FitMenu, { key: "menu", at: menu, items: menu ? items(menu.path) : [], onClose: () => setMenu(null), ariaLabel: t("editor.tab.menu") }),
  );
}

// custom: a plugin's editor for the active file ({ editor, level } — plugins.js), shown
// when inCustomEditor; the header then switches between it and the code editor.
// headerActions: the plugins' buttons for this file ({ id, label, icon, title, active, onClick }).
// panels: the plugins' panels under the editor for this file ({ id, height, minHeight, render }).
// codeExtensions: the plugins' additions to this file's CodeMirror ({ id, attach(cm) → undo }).
// codeMenus: the plugins' items for the code editor's right-click menu ({ id, items() }).
// canFormat: a plugin formats this file (the Format button shows for it too); formatsSelection:
// it formats just the selection when there is one.
// tabs: { groupId, pinned, canSplit, canCloseGroup, onCloseOthers, onCloseRight, onPin, onSplit,
// onCloseGroup, onDrop, onCopyPath } — what the tab row does beyond select/close (app.js).
export function EditorPane({
  files, activePath, onSelect, onClose, onChange, onSave, onFormat, onPrint, canFormat, formatsSelection, savingPath, onLanguageChange,
  onCursorChange, jumpTo, editorOptions, custom, inCustomEditor, onViewChange, headerActions = [], panels = [],
  codeExtensions = [], codeMenus = [], services, prompt, toast, tabs = {},
  gitConflicts = null, onResolveConflict, onBrowseExtensions,
}) {
  const { t } = useI18n();
  const paneRef = useRef(null);
  const activeFile = files.find((f) => f.path === activePath) ?? null;
  const views = activeFile?.editorViews;
  const keepDocument = useMemo(() => {
    let mounted;
    return (cm) => {
      if (cm) {
        mounted = cm;
        keepTop(cm);
        const saved = views.get(paneRef);
        if (saved) {
          cm.swapDoc(saved);
          views.delete(paneRef);
          comeBackTo(cm, saved.ceTop);
        }
      } else if (mounted) {
        // Doc.copy(true) keeps selections, scroll and undo/redo, leaving behind
        // the DOM and decorations owned by this particular editor instance.
        const copy = mounted.getDoc().copy(true);
        copy.ceTop = mounted.ceBack ?? mounted.ceTop;
        views.set(paneRef, copy);
        mounted = null;
      }
    };
  }, [views]);
  const extensionsRef = useRef(codeExtensions);
  extensionsRef.current = codeExtensions;
  const [menu, setMenu] = useState(null); // the right-click menu: { x, y, cm, extra }
  const menusRef = useRef(codeMenus);
  menusRef.current = codeMenus;
  const [find, setFind] = useState(null); // the find widget: { replace, tick } | null
  const isImage = activeFile?.kind === "image";
  // one ref for each plugin editor that opens: the one before doesn't answer for the next
  const customKey = inCustomEditor ? `${custom.editor.plugin}:${custom.editor.id}:${activeFile.path}` : null;
  const insertRef = useMemo(() => (customKey ? { current: null } : null), [customKey]);
  if (tabs.active) customInsert = insertRef;
  // Merge conflicts (conflicts.js): the blocks get their buttons while the file has markers;
  // the bar stays while git still lists the file as conflicted, to mark it resolved.
  const hasMarkers = !!activeFile && !isImage && !inCustomEditor && hasConflictMarkers(activeFile.content);
  const inGitConflict = !!activeFile && !!gitConflicts?.has(activeFile.path);
  const [conflictCount, setConflictCount] = useState(0);
  const conflictsRef = useRef(null);
  useEffect(() => {
    if (!hasMarkers) { setConflictCount(0); return; }
    let controller = null;
    const id = setTimeout(() => {
      const cm = paneCodeMirror(paneRef);
      if (!cm) return;
      controller = installConflicts(cm, { onChange: setConflictCount });
      conflictsRef.current = controller;
    }, 60);
    return () => { clearTimeout(id); controller?.dispose(); conflictsRef.current = null; };
  }, [activePath, hasMarkers]);

  // Ctrl+F / Ctrl+H in the code (codeEditing.js) open the widget; it goes away with the code
  // editor (an image, a plugin's editor).
  useEffect(() => {
    if (!tabs.active) return;
    return setFindOpener((_cm, { replace }) => setFind({ replace, tick: Date.now() }));
  }, [tabs.active]);
  useEffect(() => {
    if (!activePath || inCustomEditor || isImage) setFind(null);
  }, [activePath, inCustomEditor, isImage]);

  // Nudge CodeMirror to measure itself after a file opens / tab switches — a
  // freshly mounted editor in a flex container can otherwise render blank until
  // the next layout event.
  useEffect(() => {
    if (!activePath) return;
    const id = setTimeout(() => window.dispatchEvent(new Event("resize")), 30);
    return () => clearTimeout(id);
  }, [activePath]);

  // Report the cursor position (for the status bar). The editor remounts per
  // file (key=path), so re-hook on every tab switch.
  // The timeout lets the freshly keyed editor finish mounting first.
  useEffect(() => {
    if (!activePath || !onCursorChange) return;
    let cm = null;
    // the selection goes to the assistant (lines + text), as VS Code gives it to Claude Code
    const report = (editor) => {
      const pos = editor.getCursor();
      const from = editor.getCursor("from");
      const to = editor.getCursor("to");
      const selection = editor.somethingSelected()
        ? { start: from.line + 1, end: to.line + 1, text: editor.getSelection().slice(0, 20000) }
        : null;
      onCursorChange({ line: pos.line + 1, col: pos.ch + 1, selection });
    };
    const id = setTimeout(() => {
      cm = paneCodeMirror(paneRef);
      if (cm) { cm.on("cursorActivity", report); report(cm); }
    }, 60);
    return () => { clearTimeout(id); cm?.off("cursorActivity", report); };
  }, [activePath, onCursorChange]);

  // Settings → Editor: font size, tab size and line wrap, on CodeMirror itself (the
  // component fixes them at creation) — again for every editor that mounts.
  const { fontSize = 14, tabSize = 4, wordWrap = true, rulers = "", activeLine = true, trailingSpace = true, codeTheme = "dark" } = editorOptions ?? {};
  useEffect(() => {
    if (!activePath || inCustomEditor) return;
    const id = setTimeout(() => {
      const cm = paneCodeMirror(paneRef);
      if (!cm) return;
      const at = anchorOf(cm); // the wrap and the font size the lines again
      cm.setOption("tabSize", tabSize);
      cm.setOption("indentUnit", tabSize);
      cm.setOption("lineWrapping", wordWrap);
      cm.getWrapperElement().style.fontSize = `${fontSize}px`;
      cm.refresh();
      scrollBackTo(cm, at);
    }, 60);
    return () => clearTimeout(id);
  }, [activePath, inCustomEditor, fontSize, tabSize, wordWrap]);

  // The editor's own editing features (codeEditing.js: keys, folding, rulers…), for every
  // editor that mounts; a setting that changes applies them again.
  useEffect(() => {
    if (!activePath || inCustomEditor || isImage) return;
    let undo = null;
    const id = setTimeout(() => {
      const cm = paneCodeMirror(paneRef);
      if (!cm) return;
      const columns = String(rulers ?? "").split(/[,\s;]+/).map((n) => parseInt(n, 10)).filter((n) => Number.isFinite(n));
      undo = enhanceCodeMirror(cm, { rulers: columns, activeLine, trailingSpace, language: activeFile?.language });
    }, 50);
    return () => { clearTimeout(id); undo?.(); };
  }, [activePath, inCustomEditor, isImage, rulers, activeLine, trailingSpace]);

  // The plugins' additions to the code editor, again for every editor that mounts (the
  // editor remounts per file); each one's undo runs when the file or the list changes.
  const extensionIds = codeExtensions.map((x) => x.id).join("|");
  useEffect(() => {
    if (!activePath || inCustomEditor || !extensionIds) return;
    const undo = [];
    const id = setTimeout(() => {
      const cm = paneCodeMirror(paneRef);
      if (!cm) return;
      for (const x of extensionsRef.current) {
        try {
          const off = x.attach(cm);
          if (typeof off === "function") undo.push(off);
        } catch (err) {
          console.error(`[plugin] ${x.id}:`, err);
        }
      }
    }, 60);
    return () => {
      clearTimeout(id);
      undo.forEach((off) => { try { off(); } catch (err) { console.error(err); } });
    };
  }, [activePath, inCustomEditor, extensionIds]);

  // The right button in the code editor: our menu instead of the browser's. A click outside
  // the selection moves the cursor there first (as VS Code does); inside, the selection stays.
  useEffect(() => {
    setMenu(null);
    if (!activePath || inCustomEditor) return;
    let cm = null;
    const open = (editor, event) => {
      event.preventDefault(); // CodeMirror leaves the event alone then
      const CM = window.CodeMirror;
      const at = editor.coordsChar({ left: event.clientX, top: event.clientY }, "window");
      const inside = editor.listSelections().some((r) => !r.empty() && CM.cmpPos(r.from(), at) <= 0 && CM.cmpPos(at, r.to()) <= 0);
      if (!inside) editor.setCursor(at);
      editor.focus();
      const extra = menusRef.current.flatMap((m) => {
        try { return m.items(); } catch (err) { console.error(`[plugin] ${m.id}:`, err); return []; }
      });
      setMenu({ x: event.clientX, y: event.clientY, cm: editor, extra });
    };
    const id = setTimeout(() => {
      cm = paneCodeMirror(paneRef);
      cm?.on("contextmenu", open);
    }, 60);
    return () => { clearTimeout(id); cm?.off("contextmenu", open); };
  }, [activePath, inCustomEditor]);

  // Jump to a line/column (e.g. a project-search result). The timeout covers
  // the case where the target file just opened and its editor is still
  // mounting; `tick` retriggers repeat jumps to the same position.
  const lastJump = useRef(null);
  useEffect(() => {
    if (!jumpTo || jumpTo === lastJump.current || jumpTo.path !== activePath) return;
    const id = setTimeout(() => {
      const cm = paneCodeMirror(paneRef);
      if (!cm) return;
      lastJump.current = jumpTo;
      cm.setCursor({ line: (jumpTo.line ?? 1) - 1, ch: (jumpTo.col ?? 1) - 1 });
      cm.scrollIntoView(null, 100);
      cm.focus();
    }, 90);
    return () => clearTimeout(id);
  }, [jumpTo?.tick, activePath]);

  return h("div", { className: "ce-editor", ref: paneRef },
    (files.length > 0 || tabs.canCloseGroup) && h(EditorTabs, { files, activePath, onSelect, onClose, pinned: [], ...tabs }),
    !activeFile
      ? h("div", { className: "ce-editor-empty" },
          h(EmptyState, {
            title: t("editor.noFileOpen"),
            description: t("editor.noFileOpenHint"),
            action: onBrowseExtensions && h(Button, { variant: "text", onClick: onBrowseExtensions }, t("settings.section.extensions")),
          }),
        )
      : h("div", { className: "ce-editor-body" },
          h("div", { className: "ce-editor-header" },
            h("span", { className: "ce-editor-path" },
              activeFile.path,
              activeFile.dirty && h("span", { className: "ce-editor-dirty" }, " ●"),
            ),
            custom && h("div", { className: "ce-view-switch", role: "group", ariaLabel: t("editor.viewMode") },
              [["custom", text(custom.editor.label) ?? t("editor.visual"), text(custom.editor.title)],
                ["source", text(custom.editor.sourceLabel) ?? t("editor.code"), t("editor.sourceTitle")],
              ].map(([key, label, title]) => h("button", {
                key, type: "button",
                className: (key === "custom") === inCustomEditor ? "is-active" : "",
                title,
                onClick: () => onViewChange(activeFile.path, key),
              }, label))),
            headerActions.map((a) => h(Button, {
              key: a.id,
              variant: a.active ? "tonal" : "text",
              title: a.title,
              onClick: a.onClick,
            }, a.icon && h("i", { className: `bi bi-${a.icon}` }), a.label ? ` ${a.label}` : null)),
            (canFormat || FORMATTABLE.has(activeFile.language)) && h(Button, {
              variant: "text",
              title: t("editor.formatTitle"),
              onClick: () => onFormat?.(),
            }, t("editor.format")),
            !isImage && h(Button, {
              variant: "tonal",
              title: t("editor.saveTitle"),
              disabled: !activeFile.dirty || savingPath === activeFile.path,
              onClick: () => onSave(activeFile.path),
            }, savingPath === activeFile.path ? h(Spinner, { size: "sm" }) : t("editor.save")),
          ),
          (hasMarkers || inGitConflict) && !isImage && !inCustomEditor && h("div", {
            className: `ce-conflict-bar${hasMarkers ? "" : " is-resolved"}`, role: "status",
          },
            h("i", { className: `bi ${hasMarkers ? "bi-exclamation-triangle" : "bi-check2-circle"}` }),
            h("span", { className: "ce-conflict-bar-text" },
              hasMarkers ? t("editor.conflicts.count", { count: conflictCount }) : t("editor.conflicts.none")),
            hasMarkers && h(IconButton, { label: t("editor.conflicts.prev"), variant: "text", onClick: () => conflictsRef.current?.prev() },
              h("i", { className: "bi bi-chevron-up" })),
            hasMarkers && h(IconButton, { label: t("editor.conflicts.next"), variant: "text", onClick: () => conflictsRef.current?.next() },
              h("i", { className: "bi bi-chevron-down" })),
            hasMarkers && h(Button, { variant: "text", title: t("editor.conflicts.allOursTitle"), onClick: () => conflictsRef.current?.acceptAll("ours") },
              t("editor.conflicts.allOurs")),
            hasMarkers && h(Button, { variant: "text", title: t("editor.conflicts.allTheirsTitle"), onClick: () => conflictsRef.current?.acceptAll("theirs") },
              t("editor.conflicts.allTheirs")),
            inGitConflict && onResolveConflict && h(Button, {
              variant: hasMarkers ? "text" : "tonal", disabled: hasMarkers, title: t("editor.conflicts.resolveTitle"),
              onClick: () => onResolveConflict(activeFile.path),
            }, t("editor.conflicts.resolve")),
          ),
          inCustomEditor ? custom.editor.render({
            key: customKey,
            path: activeFile.path,
            value: activeFile.content,
            onChange: (content) => onChange(activeFile.path, content),
            onCursorChange,
            prompt,
            toast,
            jumpTo,
            insertRef,
          }, services) : isImage ? h(ImageView, { key: activeFile.path, path: activeFile.path, version: activeFile.mtime ?? 0 })
          : h("div", { className: "ce-code-area" },
            h(FullCodeEditor, {
              key: activeFile.path,
              onReady: keepDocument,
              value: activeFile.content,
              onChange: (content) => onChange(activeFile.path, content),
              language: activeFile.language,
              // data.js keeps the labels; plain text's is the one in the interface's language
              languages: LANGUAGES.map((l) => (l.value === "text/plain" ? { ...l, label: t("editor.plainText") } : l)),
              onLanguageChange: (language) => onLanguageChange(activeFile.path, language),
              // only where something reads the language: without it, every file would be "no errors"
              onCheckSyntax: LINTED.has(activeFile.language) ? checkSyntax : null,
              onLint: lintCode,
              labels: toolbarLabels(t),
              showSnippets: false,
              // dark, as always; or the theme's ("auto": FluxaWay follows <html data-theme>, else the system)
              theme: codeTheme === "auto" ? "auto" : "dark",
              height: "100%",
              className: "ce-editor-cm",
            }),
            find && h(FindWidget, {
              key: "find", mode: find, editorKey: activeFile.path,
              getCM: () => paneCodeMirror(paneRef),
              onClose: () => setFind(null),
            }),
          ),
          panels.map((panel) => h(EditorPanel, { key: panel.id, panel })),
        ),
    h(CodeEditorMenu, {
      key: "menu", at: menu, extra: menu?.extra, canFormat: canFormat || FORMATTABLE.has(activeFile?.language),
      formatsSelection, onFormat, onPrint, toast, onClose: () => setMenu(null),
    }),
  );
}
