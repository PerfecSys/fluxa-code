// Git blame in the code editor (CodeMirror 5): a gutter before the line numbers with who
// last changed each line and when (once per run of lines of the same commit), the commit's
// message on hover, and a click that shows the commit in the Git panel. It describes the
// file as it is on disk: after an edit the column dims until the file is saved (the editor
// then installs it again, with the new mtime).

import { t, i18n } from "../../i18n.js";

export const BLAME_GUTTER = "ce-blame-gutter";

// "agora", "há 5 minutos", "há 3 horas", "ontem", "há 12 dias", then a short date.
function when(seconds, locale) {
  if (!seconds) return "";
  const date = new Date(seconds * 1000);
  const minutes = (Date.now() - date.getTime()) / 60000;
  const days = minutes / 1440;
  try {
    if (days < 30) {
      const auto = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
      const always = new Intl.RelativeTimeFormat(locale, { numeric: "always" });
      if (minutes < 1) return auto.format(0, "second");
      if (minutes < 60) return always.format(-Math.round(minutes), "minute");
      if (days < 1) return always.format(-Math.round(minutes / 60), "hour");
      return auto.format(-Math.round(days), "day");
    }
    return new Intl.DateTimeFormat(locale, { day: "2-digit", month: "short", year: days > 365 ? "numeric" : undefined }).format(date);
  } catch {
    return date.toISOString().slice(0, 10);
  }
}

export function installBlame(cm, { path, onOpenCommit, onError }) {
  if (!cm || !path) return () => {};
  let disposed = false;
  const wrapper = cm.getWrapperElement();
  const gutters = cm.getOption("gutters") ?? [];
  const hadGutter = gutters.includes(BLAME_GUTTER);
  if (!hadGutter) cm.setOption("gutters", [BLAME_GUTTER, ...gutters]);
  wrapper.classList.add("ce-blame-on");

  const stale = () => wrapper.classList.add("ce-blame-stale");
  cm.on("change", stale);

  (async () => {
    try {
      const res = await fetch(`/api/git/blame?path=${encodeURIComponent(path)}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail ?? t("git.commandFailed", { command: "blame" }));
      if (disposed) return;
      const locale = i18n.locale;
      cm.operation(() => {
        const total = Math.min(data.lines.length, cm.lineCount());
        let previous = null;
        for (let i = 0; i < total; i++) {
          const hash = data.lines[i];
          const info = data.commits[hash] ?? {};
          const el = document.createElement("div");
          el.className = `ce-blame-line${hash !== previous ? " ce-blame-first" : ""}${info.uncommitted ? " ce-blame-uncommitted" : ""}`;
          if (hash !== previous) {
            const text = info.uncommitted ? t("editor.blame.uncommitted") : `${info.author ?? "?"} · ${when(info.time, locale)}`;
            el.textContent = text;
            el.title = info.uncommitted ? text : `${info.short} · ${info.author ?? ""} <${info.email ?? ""}>\n${new Date((info.time ?? 0) * 1000).toLocaleString(locale)}\n${info.summary ?? ""}`;
            if (!info.uncommitted && onOpenCommit) {
              el.classList.add("is-link");
              el.addEventListener("click", () => onOpenCommit(hash));
            }
          }
          cm.setGutterMarker(i, BLAME_GUTTER, el);
          previous = hash;
        }
      });
    } catch (err) {
      if (!disposed) onError?.(err.message);
    }
  })();

  return () => {
    disposed = true;
    cm.off("change", stale);
    try {
      cm.clearGutter(BLAME_GUTTER);
      if (!hadGutter) cm.setOption("gutters", (cm.getOption("gutters") ?? []).filter((g) => g !== BLAME_GUTTER));
    } catch { /* the editor is gone */ }
    wrapper.classList.remove("ce-blame-on", "ce-blame-stale");
  };
}
