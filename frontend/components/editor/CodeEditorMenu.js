// The code editor's right-click menu: the plugins' items for the file first (Bancos: run the
// SQL), then cut/copy/paste, upper/lower case, comment, format and select all.

import { h, useI18n } from "/dist/fluxaway.js";
import { FitMenu, menuLabel as label, menuIcon as icon } from "../common/FitMenu.js";

const titleCase = (text) => text.toLowerCase().replace(/(^|[^\p{L}\p{N}_'’])(\p{L})/gu, (_, before, letter) => before + letter.toUpperCase());

// at: { x, y, cm } — where the click was and the editor's CodeMirror — or null.
// extra: the plugins' items. onFormat: formats (the selection when formatsSelection).
export function CodeEditorMenu({ at, extra = [], canFormat, formatsSelection, onFormat, onPrint, toast, onClose }) {
  const { t } = useI18n();
  if (!at) return null;
  const { cm } = at;
  const selected = cm.somethingSelected();

  const copy = async () => {
    const text = cm.getSelection();
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      cm.focus();
      document.execCommand("copy"); // CodeMirror keeps the selection in its textarea
    }
    return text;
  };
  const paste = async () => {
    try {
      const text = await navigator.clipboard.readText();
      cm.replaceSelection(text);
      cm.focus();
    } catch {
      toast?.info(t("editor.menu.pasteBlocked"));
      cm.focus();
    }
  };
  // Upper/lower case: on the selection, or the word at the cursor; it stays selected.
  const change = (fn) => () => {
    if (!cm.somethingSelected()) {
      const word = cm.findWordAt(cm.getCursor());
      cm.setSelection(word.anchor, word.head);
    }
    cm.replaceSelections(cm.getSelections().map(fn), "around");
    cm.focus();
  };
  const plugin = extra.map((item, i) => ({
    key: `x${i}`, label: label(item.label, item.hint), icon: icon(item.icon), disabled: item.disabled,
    onClick: () => { cm.focus(); item.onClick?.(); },
  }));

  const items = [
    ...plugin,
    ...(plugin.length ? [{ key: "d0", divider: true }] : []),
    { key: "cut", label: label(t("editor.menu.cut"), "Ctrl+X"), icon: icon("scissors"), disabled: !selected,
      onClick: async () => { await copy(); cm.replaceSelection(""); cm.focus(); } },
    { key: "copy", label: label(t("editor.menu.copy"), "Ctrl+C"), icon: icon("copy"), disabled: !selected,
      onClick: async () => { await copy(); cm.focus(); } },
    { key: "paste", label: label(t("editor.menu.paste"), "Ctrl+V"), icon: icon("clipboard"), onClick: paste },
    { key: "d1", divider: true },
    { key: "upper", label: label(t("editor.menu.upper")), icon: icon("alphabet-uppercase"), onClick: change((s) => s.toUpperCase()) },
    { key: "lower", label: label(t("editor.menu.lower")), icon: icon("alphabet"), onClick: change((s) => s.toLowerCase()) },
    { key: "title", label: label(t("editor.menu.title")), icon: icon("type"), onClick: change(titleCase) },
    { key: "d2", divider: true },
    { key: "comment", label: label(t("editor.menu.comment"), "Ctrl+/"), icon: icon("chat-left-text"),
      onClick: () => { cm.toggleComment?.(); cm.focus(); } },
    ...(canFormat ? [{
      key: "format", label: label(t(selected && formatsSelection ? "editor.menu.formatSelection" : "editor.menu.formatDocument"), "Shift+Alt+F"),
      icon: icon("text-indent-left"), onClick: () => onFormat?.(),
    }] : []),
    { key: "all", label: label(t("editor.menu.selectAll"), "Ctrl+A"), icon: icon("textarea-t"),
      onClick: () => { cm.execCommand("selectAll"); cm.focus(); } },
    ...(onPrint ? [{ key: "d3", divider: true }, {
      key: "print", label: label(t(selected ? "editor.menu.printSelection" : "editor.menu.print"), "Ctrl+Alt+P"), icon: icon("printer"),
      onClick: () => onPrint(),
    }] : []),
  ];

  return h(FitMenu, { at, items, onClose, ariaLabel: t("editor.menu.label") });
}
