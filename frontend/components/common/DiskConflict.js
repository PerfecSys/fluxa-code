import { h, useState, useCallback, useRef } from "/dist/fluxaway.js";
import { Dialog, Button } from "/dist/fluxaway-components.js";
import { DiffView } from "../assistant/DiffView.js";
// The store's t, not useI18n(): app.js calls this hook above its I18n.provide (dialogs.js says why).
import { t } from "../../i18n.js";

// A file that changed on disk while it has changes here: which of the two stays. Resolves to
// "mine", "disk" or null (decided later: the dialog closed). One question at a time — a second
// waits for the first to be answered (an autosave of two files, a check of the disk meanwhile).
//   ask({ path, mine, disk, reason, saving }): disk is the disk's text (null: it can't be shown
//   here — reason says why); saving: the question comes from a save, which wrote nothing.
export function useDiskConflict() {
  const [state, setState] = useState(null); // { path, mine, disk, reason, saving, resolve }
  const [comparing, setComparing] = useState(false);
  const queueRef = useRef(Promise.resolve());

  const ask = useCallback((question) => {
    const answer = queueRef.current.then(() => new Promise((resolve) => {
      setComparing(false);
      setState({ ...question, resolve });
    }));
    queueRef.current = answer.catch(() => null);
    return answer;
  }, []);

  const settle = (result) => {
    state?.resolve(result);
    setState(null);
  };

  const dialog = state && h(Dialog, {
    open: true, onClose: () => settle(null), title: t("app.disk.title"),
    className: `ce-disk-dialog${comparing ? " is-comparing" : ""}`,
  },
    h("p", { className: "ce-dialog-message" },
      t("app.changedOnDisk", { path: state.path }),
      state.saving ? ` ${t("app.disk.nothingWritten")}` : "",
      state.disk === null ? `\n${state.reason ?? ""}` : ""),
    comparing && h("div", { className: "ce-disk-compare" },
      h("p", { className: "ce-disk-legend" },
        h("span", { className: "ce-diff-del" }, `− ${t("app.disk.legendDisk")}`),
        h("span", { className: "ce-diff-add" }, `+ ${t("app.disk.legendMine")}`)),
      h(DiffView, { oldContent: state.disk, newContent: state.mine })),
    h("div", { className: "ce-dialog-actions" },
      h(Button, { variant: "text", onClick: () => settle(null) }, t("app.disk.later")),
      state.disk !== null && h(Button, { variant: "text", onClick: () => setComparing((c) => !c) },
        t(comparing ? "app.disk.hideCompare" : "app.disk.compare")),
      state.disk !== null && h(Button, { variant: "tonal", onClick: () => settle("disk") }, t("app.disk.loadDisk")),
      h(Button, { variant: "contained", onClick: () => settle("mine") }, t("app.disk.keepMine")),
    ),
    h("p", { className: "ce-disk-hint" },
      t(state.saving ? "app.disk.hintMineNow" : "app.disk.hintMine"), state.disk !== null ? ` ${t("app.disk.hintDisk")}` : ""),
  );

  return { ask, dialog };
}
