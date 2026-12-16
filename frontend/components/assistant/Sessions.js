// Earlier conversations of the folder — the assistant's own (Claude Code's transcripts, Codex's
// threads), so the ones from the terminal or VS Code show too: { id, title, updated (s), messages? }
// (Codex's threads don't say how many messages).
// A click puts one back on screen; the next message continues it. The list has its own view in
// the panel, with a search in what the user wrote in all of them (searchUrl?q=: a hit copies, or
// opens its conversation at it); an empty conversation shows the latest three.

import { h, useRef, useState, useEffect, useI18n } from "/dist/fluxaway.js";
import { IconButton, Spinner } from "/dist/fluxaway-components.js";
import { i18n, t } from "/i18n.js";
import { CopyButton } from "./copy.js";

const DAY = 86400000;

// When, the way people say it: "agora", "há 5 min", "há 2 h", "ontem", "há 3 dias", "12 de set."
export function ago(seconds, now = Date.now()) {
  const then = new Date(seconds * 1000);
  const minutes = Math.max(0, Math.floor((now - then) / 60000));
  if (minutes < 1) return t("assistant.agoNow");
  if (minutes < 60) return t("assistant.agoMinutes", { minutes });
  const today = new Date(now);
  today.setHours(0, 0, 0, 0);
  if (then >= today) return t("assistant.agoHours", { hours: Math.floor(minutes / 60) });
  const day = new Date(then);
  day.setHours(0, 0, 0, 0);
  const days = Math.round((today - day) / DAY); // round: a day with a DST change is not 24 h
  if (days === 1) return t("assistant.yesterday");
  if (days < 7) return t("assistant.agoDays", { days });
  const year = then.getFullYear() === today.getFullYear() ? undefined : "numeric";
  return i18n.formatDate(then, { day: "numeric", month: "short", year });
}

const count = (n) => t("assistant.messageCount", { count: n });

// compact: one line — the title, and when on the right (an empty conversation's latest ones)
function Session({ session, onPick, compact = false }) {
  if (compact) {
    return h("button", { type: "button", className: "ce-session is-compact", title: session.title, onClick: () => onPick(session) },
      h("span", { className: "ce-session-title" }, session.title),
      h("span", { className: "ce-session-meta" }, ago(session.updated)));
  }
  return h("button", {
    type: "button", className: "ce-session", title: session.title, onClick: () => onPick(session),
  },
    h("span", { className: "ce-session-title" }, session.title),
    h("span", { className: "ce-session-meta" },
      session.messages == null ? ago(session.updated) : `${ago(session.updated)} · ${count(session.messages)}`));
}

const flat = (text) => text.replace(/\s+/g, " ").trim();

// A prompt found: around the match, the conversation's title (unless the prompt is it) and when
function Hit({ hit, onOpen }) {
  const { t } = useI18n();
  const [start, end] = hit.match;
  const from = Math.max(0, start - 50);
  const to = Math.min(hit.text.length, end + 150);
  const first = flat(hit.title).replace(/…$/, "").startsWith(flat(hit.text).slice(0, 60));
  return h("div", { className: "ce-hit" },
    h("button", { type: "button", className: "ce-session", title: t("assistant.openAtPrompt"), onClick: onOpen },
      h("span", { className: "ce-hit-text" },
        from > 0 ? "…" : "", hit.text.slice(from, start), h("mark", null, hit.text.slice(start, end)),
        hit.text.slice(end, to), to < hit.text.length ? "…" : ""),
      h("span", { className: "ce-session-meta" }, first ? ago(hit.updated) : `${hit.title} · ${ago(hit.updated)}`)),
    h(CopyButton, { text: hit.text, className: "ce-hit-copy" }));
}

// onPick(session, hit?): hit = { query, text } — the conversation opens at that prompt
export function SessionList({ sessions, onPick, onClose, searchUrl, emptyText = null }) {
  const { t } = useI18n();
  const field = useRef(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState(null); // null: not searching; "searching"; the hits
  useEffect(() => { field.current?.focus(); }, []); // Escape goes back, Tab walks the list

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) {
      setHits(null);
      return undefined;
    }
    const asked = new AbortController();
    const timer = setTimeout(() => {
      setHits("searching");
      fetch(`${searchUrl}?q=${encodeURIComponent(q)}`, { signal: asked.signal })
        .then((r) => r.json()).then((d) => setHits(d.hits ?? []))
        .catch((err) => { if (err.name !== "AbortError") setHits([]); });
    }, 250);
    return () => { clearTimeout(timer); asked.abort(); };
  }, [query]);

  const found = () => (hits === "searching"
    ? h(Spinner, { label: t("assistant.searching") })
    : hits.length
      ? h("div", { className: "ce-sessions-list" }, hits.map((hit, i) => h(Hit, {
        key: `${hit.session}:${i}`, hit,
        onOpen: () => onPick({ id: hit.session, title: hit.title }, { query: query.trim(), text: hit.text }),
      })))
      : h("p", { className: "ce-sessions-none" }, t("assistant.searchNone")));
  return h("div", {
    className: "ce-sessions", onKeyDown: (e) => { if (e.key === "Escape") onClose(); },
  },
    h("div", { className: "ce-sessions-head" },
      h("i", { className: "bi bi-clock-history" }),
      h("span", null, t("assistant.pastSessions")),
      h(IconButton, { label: t("assistant.backToConversation"), variant: "text", onClick: onClose }, h("i", { className: "bi bi-x-lg" }))),
    h("div", { className: "ce-search-input-row ce-sessions-search" },
      h("input", {
        ref: field, className: "ce-search-input", type: "text", spellcheck: "false", value: query,
        placeholder: t("assistant.searchSessions"), onInput: (e) => setQuery(e.target.value),
        onKeyDown: (e) => { if (e.key === "Escape" && query) { e.stopPropagation(); setQuery(""); } },
      })),
    hits !== null
      ? found()
      : sessions === null
        ? h(Spinner, { label: t("assistant.readingSessions") })
        : sessions.length
          ? h("div", { className: "ce-sessions-list" }, sessions.map((s) => h(Session, { key: s.id, session: s, onPick })))
          : h("p", { className: "ce-sessions-none" }, emptyText ?? t("assistant.noSessions")));
}

// The empty conversation's "pick up where you left": the latest three.
export function RecentSessions({ sessions, onPick, onAll }) {
  const { t } = useI18n();
  if (!sessions?.length) return null;
  return h("div", { className: "ce-sessions-recent" },
    h("div", { className: "ce-prompts-head" },
      h("span", null, t("assistant.recentSessions")),
      sessions.length > 3 && h("button", { type: "button", className: "ce-prompts-new", onClick: onAll },
        h("i", { className: "bi bi-clock-history" }), ` ${t("assistant.seeAll")}`)),
    h("div", { className: "ce-sessions-list" },
      sessions.slice(0, 3).map((s) => h(Session, { key: s.id, session: s, onPick, compact: true }))));
}
