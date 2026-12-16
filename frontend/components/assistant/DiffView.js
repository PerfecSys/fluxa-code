import { h, useMemo, useI18n } from "/dist/fluxaway.js";
import { diffLines, collapseContext } from "./diff.js";

// A change to a file, line by line (unchanged runs folded). oldContent null or undefined:
// a new file, every line added.
export function DiffView({ oldContent, newContent }) {
  const { t } = useI18n();
  // null = too large to diff; caller falls back to the plain content view.
  const ops = useMemo(() => {
    const isNew = oldContent === null || oldContent === undefined;
    const full = isNew
      ? (newContent ?? "").split("\n").map((text) => ({ type: "add", text }))
      : diffLines(oldContent, newContent ?? "");
    return full && collapseContext(full);
  }, [oldContent, newContent]);

  if (!ops) return h("pre", { className: "ce-proposal-content" }, newContent);

  return h("div", { className: "ce-diff" },
    ops.map((op, i) => op.type === "skip"
      ? h("div", { key: i, className: "ce-diff-skip" }, t("assistant.unchangedLines", { count: op.count }))
      : h("div", { key: i, className: `ce-diff-line ce-diff-${op.type}` },
          h("span", { className: "ce-diff-sign" }, op.type === "add" ? "+" : op.type === "del" ? "−" : " "),
          h("span", { className: "ce-diff-text" }, op.text),
        )),
  );
}
