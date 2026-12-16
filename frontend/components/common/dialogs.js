import { h, useState, useCallback, useRef, useEffect } from "/dist/fluxaway.js";
import { Dialog, Button, TextField } from "/dist/fluxaway-components.js";
// The store's t, not useI18n(): app.js calls these hooks above its I18n.provide, where
// useI18n() would still be FluxaWay's default (English, without the editor's texts).
import { t } from "../../i18n.js";

// Promise-based confirm() dialog, styled like the rest of the app instead of
// the native browser confirm(). Render `dialog` once, near the app root.
export function useConfirm() {
  const [state, setState] = useState(null); // { message, resolve }

  const confirm = useCallback((message) => new Promise((resolve) => setState({ message, resolve })), []);

  const settle = (result) => {
    state?.resolve(result);
    setState(null);
  };

  const dialog = state && h(Dialog, { open: true, onClose: () => settle(false), title: t("common.confirm") },
    h("p", { className: "ce-dialog-message" }, state.message),
    h("div", { className: "ce-dialog-actions" },
      h(Button, { variant: "text", onClick: () => settle(false) }, t("common.cancel")),
      h(Button, { variant: "danger", onClick: () => settle(true) }, t("common.confirm")),
    ),
  );

  return { confirm, dialog };
}

// Promise-based prompt() dialog — resolves to the entered string, or null on cancel.
export function usePrompt() {
  const [state, setState] = useState(null); // { message, value, resolve }
  const inputRef = useRef(null);

  const prompt = useCallback((message, initialValue = "") =>
    new Promise((resolve) => setState({ message, value: initialValue, resolve })), []);

  useEffect(() => {
    if (state) queueMicrotask(() => inputRef.current?.focus());
  }, [!!state]);

  const settle = (result) => {
    state?.resolve(result);
    setState(null);
  };

  const submit = () => {
    const value = state.value.trim();
    settle(value || null);
  };

  const dialog = state && h(Dialog, { open: true, onClose: () => settle(null), title: state.message },
    h(TextField, {
      ref: inputRef,
      value: state.value,
      onInput: (e) => setState((s) => ({ ...s, value: e.target.value })),
      // preventDefault: the dialog closes on keydown and focus returns to the button that
      // opened it — without this, the same Enter's keypress "clicks" that button again.
      onKeyDown: (e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } },
    }),
    h("div", { className: "ce-dialog-actions" },
      h(Button, { variant: "text", onClick: () => settle(null) }, t("common.cancel")),
      h(Button, { variant: "contained", onClick: submit }, t("common.ok")),
    ),
  );

  return { prompt, dialog };
}

// Promise-based choice among a few buttons — resolves to the picked option's value, or
// null on cancel. options: [{ value, label, variant? }] (the last one is the main button).
export function useChoose() {
  const [state, setState] = useState(null); // { title, message, options, resolve }

  const choose = useCallback((message, options, title = t("common.choose")) =>
    new Promise((resolve) => setState({ title, message, options, resolve })), []);

  const settle = (result) => {
    state?.resolve(result);
    setState(null);
  };

  const dialog = state && h(Dialog, { open: true, onClose: () => settle(null), title: state.title },
    h("p", { className: "ce-dialog-message" }, state.message),
    h("div", { className: "ce-dialog-actions" },
      h(Button, { variant: "text", onClick: () => settle(null) }, t("common.cancel")),
      state.options.map((o, i) => h(Button, {
        key: String(o.value),
        variant: o.variant ?? (i === state.options.length - 1 ? "contained" : "tonal"),
        onClick: () => settle(o.value),
      }, o.label)),
    ),
  );

  return { choose, dialog };
}
