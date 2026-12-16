// The toast stack, like FluxaWay's ToastStack, but each toast gets a stable onClose.
// ToastStack hands every Toast a new closure on each render, and Toast restarts its
// auto-dismiss timer whenever onClose changes: the editor re-renders all the time (polling,
// the editor, the status bar), so its toasts never went away. Drop it once FluxaWay
// ships the fix (branch fix/toast-timer).

import { h, useCallback } from "/dist/fluxaway.js";
import { Toast } from "/dist/fluxaway-components.js";

function ToastItem({ t, dismiss }) {
  const close = useCallback(() => dismiss(t.id), [t.id, dismiss]);
  return h(Toast, {
    open: true, variant: t.variant, title: t.title, message: t.message, duration: t.duration,
    onClose: close,
  });
}

export function Toasts({ toasts, dismiss }) {
  if (!toasts.length) return null;
  return h("div", { className: "m-toast-stack", ariaLive: "polite" },
    toasts.map((t) => h(ToastItem, { key: t.id, t, dismiss })));
}
