import { h, useI18n } from "/dist/fluxaway.js";
// CodeMirror mode → label. Plain text's is the one in the interface's language (layout.plainText,
// at render); an image says so.
import { LANGUAGE_LABELS } from "../../data.js";

// the encoding a file was read in, as editors name it (it is saved in the same one)
const ENCODING_LABELS = { "utf-8": "UTF-8", cp1252: "Windows-1252", "latin-1": "ISO-8859-1" };

export function StatusBar({ file, cursor, words = null, dirtyCount, onSaveAll, branch, changeCount, ahead = 0, behind = 0, operation = null, onOpenGit, tabSize = 4, update = null, onOpenUpdate }) {
  const { t, formatNumber } = useI18n();
  return h("footer", { className: "ce-statusbar" },
    h("div", { className: "ce-statusbar-left" },
      branch && h("button", {
        type: "button",
        className: "ce-statusbar-item ce-statusbar-btn ce-statusbar-branch",
        title: t("layout.openGitPanel"),
        onClick: onOpenGit,
      },
        h("i", { className: "bi bi-git" }), ` ${branch}`,
        // a merge/rebase waiting for the user, in the warning colour
        operation && h("span", { className: "ce-statusbar-operation" }, ` | ${t(`layout.operation.${operation}`)}`),
        changeCount > 0 ? ` (${changeCount})` : "",
        ahead > 0 ? ` ↑${ahead}` : "",
        behind > 0 ? ` ↓${behind}` : "",
      ),
      file && h("span", { className: "ce-statusbar-item ce-statusbar-path", title: file.path },
        file.path,
        file.dirty && h("span", { className: "ce-statusbar-dirty-dot" }, " ●"),
      ),
    ),
    h("div", { className: "ce-statusbar-right" },
      update && h("button", {
        type: "button",
        className: "ce-statusbar-item ce-statusbar-btn ce-statusbar-update",
        title: t("layout.updateTitle", { version: update.latest }),
        onClick: onOpenUpdate,
      }, h("i", { className: "bi bi-arrow-up-circle" }), ` ${t("layout.update", { version: update.latest })}`),
      dirtyCount > 0 && h("button", {
        type: "button",
        className: "ce-statusbar-item ce-statusbar-btn ce-statusbar-unsaved",
        title: t("layout.saveAllTitle"),
        onClick: onSaveAll,
      }, `● ${t("layout.unsaved", { count: dirtyCount })}`),
      words !== null && h("span", { className: "ce-statusbar-item" }, t("layout.words", { count: words, words: formatNumber(words) })),
      file && cursor && h("span", { className: "ce-statusbar-item" }, t("layout.cursor", { line: cursor.line, col: cursor.col })),
      file && words === null && h("span", { className: "ce-statusbar-item" }, t("layout.spaces", { size: tabSize })),
      file && h("span", { className: "ce-statusbar-item" }, file.kind === "image" ? t("layout.image") : file.language === "text/plain" ? t("layout.plainText") : LANGUAGE_LABELS[file.language] ?? file.language),
      file?.kind !== "image" && h("span", { className: "ce-statusbar-item" }, ENCODING_LABELS[file?.encoding] ?? "UTF-8"),
    ),
  );
}
