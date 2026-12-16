import { h, useI18n } from "/dist/fluxaway.js";
import { Menu } from "/dist/fluxaway-components.js";
import { activeCodeMirror } from "../editor/EditorPane.js";

// Grab the CodeMirror instance of the currently focused/visible editor. CodeMirror
// stores its instance on the .CodeMirror DOM node, so we can drive edit actions
// (undo/find/…) from the menu without threading a ref through the component tree.
// The focus goes back to the code first: what the action opens (the line to go to) keeps its own.
function withCM(fn) {
  const cm = activeCodeMirror();
  if (cm) { cm.focus(); fn(cm); }
}

export function MenuBar({
  hasActiveFile,
  onNewFile, onNewFolder, onOpenFolder, onOpenFile,
  onSave, onSaveAll, onCloseTab, onPrint, onSettings,
  onToggleTerminal, onToggleAssistant, onCommandPalette, onRefreshTree, onSearchProject, onExtensions, onGotoSymbol, onSplit,
  onAbout,
}) {
  const { t } = useI18n();
  const fileItems = [
    { label: t("layout.newFile"), onClick: onNewFile },
    { label: t("layout.newFolder"), onClick: onNewFolder },
    { divider: true },
    onOpenFolder && { label: t("layout.openFolder"), onClick: onOpenFolder }, // not with one folder fixed
    { label: t("layout.openFile"), onClick: onOpenFile },
    { divider: true },
    { label: t("layout.save"), onClick: () => hasActiveFile && onSave() },
    { label: t("layout.saveAll"), onClick: onSaveAll },
    { label: t("layout.closeTab"), onClick: () => hasActiveFile && onCloseTab() },
    { divider: true },
    { label: t("layout.print"), onClick: onPrint },
    { divider: true },
    { label: t("layout.settings"), onClick: onSettings },
  ].filter(Boolean);

  const editItems = [
    { label: t("layout.undo"), onClick: () => withCM((cm) => cm.undo()) },
    { label: t("layout.redo"), onClick: () => withCM((cm) => cm.redo()) },
    { divider: true },
    { label: t("layout.find"), onClick: () => withCM((cm) => cm.execCommand("find")) },
    { label: t("layout.replace"), onClick: () => withCM((cm) => cm.execCommand("replace")) },
    { label: t("layout.searchProject"), onClick: onSearchProject },
    { divider: true },
    { label: t("layout.gotoSymbol"), onClick: onGotoSymbol },
    { label: t("layout.gotoLine"), onClick: () => withCM((cm) => cm.execCommand("goToLine")) },
    { divider: true },
    { label: t("layout.selectAll"), onClick: () => withCM((cm) => cm.execCommand("selectAll")) },
    { label: t("layout.toggleComment"), onClick: () => withCM((cm) => cm.toggleComment?.()) },
    { divider: true },
    { label: t("layout.foldAll"), onClick: () => withCM((cm) => cm.execCommand("foldAll")) },
    { label: t("layout.unfoldAll"), onClick: () => withCM((cm) => cm.execCommand("unfoldAll")) },
  ];

  const viewItems = [
    { label: t("layout.split"), onClick: onSplit },
    onToggleTerminal && { label: t("layout.toggleTerminal"), onClick: onToggleTerminal },
    { label: t("layout.toggleAssistant"), onClick: onToggleAssistant },
    { label: t("layout.commandPalette"), onClick: onCommandPalette },
    { divider: true },
    { label: t("layout.refreshTree"), onClick: onRefreshTree },
    { divider: true },
    { label: t("layout.extensions"), onClick: onExtensions },
  ].filter(Boolean);

  const helpItems = [
    { label: t("layout.about"), onClick: onAbout },
  ];

  const trigger = (label) => h("button", { type: "button", className: "ce-menubar-btn" }, label);

  return h("nav", { className: "ce-menubar" },
    h(Menu, { trigger: trigger(t("layout.menuFile")), items: fileItems }),
    h(Menu, { trigger: trigger(t("layout.menuEdit")), items: editItems }),
    h(Menu, { trigger: trigger(t("layout.menuView")), items: viewItems }),
    h(Menu, { trigger: trigger(t("layout.menuHelp")), items: helpItems }),
  );
}
