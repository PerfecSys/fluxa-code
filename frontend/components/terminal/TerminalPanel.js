import { h, useRef, useEffect, useState, useCallback, useI18n } from "/dist/fluxaway.js";
import { IconButton } from "/dist/fluxaway-components.js";
import { i18n } from "../../i18n.js";

// The integrated terminal: a dock of xterm.js sessions (xterm is loaded globally from
// index.html), each bridged to its own backend PTY over a WebSocket. Every session stays
// mounted while the panel lives — only the active one is displayed — so toggling the
// panel or switching tabs never loses a shell. The shell dropdown picks the shell for
// NEW sessions; existing ones keep theirs. Closing the last tab hides the panel
// (onClose); when it shows again a fresh session starts.
//
// ── Imperative API for the rest of the app: `terminals` ─────────────────────────────
//   terminals.run(command)   types `command` + Enter into the ACTIVE session. With no
//                            session it starts one. If the panel is hidden (or not even
//                            mounted) it first calls terminals.requestOpen() and the
//                            command waits until the session's shell is connected. A
//                            session whose shell ended stays as it is, to be read: the
//                            command gets a new one, with the same shell.
//   terminals.requestOpen    set by app.js — () => { setTerminalMounted(true);
//                            setTerminalOpen(true) } — so the dock can ask for the
//                            panel to be shown. Null until set: run() then only types
//                            into an already-mounted dock.
//   await terminals.activeShell(chosen)  → { id, kind } of the active session, or of the one
//                            a run() would open (chosen: the shell of the settings, for when
//                            the dock was never open): kind "powershell" | "cmd" | "posix"
//                            (bash/zsh/… and WSL distros), so a caller can pick
//                            `python` vs `python3`, `;` vs `&&`, quoting, and so on.
//   terminals.newSession()   opens one more tab (what the "+" button does).
// Enter is "\r" for every shell: xterm sends that for the Enter key, the PTY (Unix) and
// ConPTY (Windows) both read it as end of line.
export const terminals = {
  requestOpen: null,
  run(command) {
    if (!dock) {
      // Nothing mounted yet: ask for the panel; the first session flushes this queue.
      pendingBeforeMount.push(command);
      terminals.requestOpen?.();
      return;
    }
    dock.run(command);
  },
  async activeShell(chosen = "") {
    const shells = await fetch("/api/terminal/shells").then((r) => r.json()).then((d) => d.shells ?? []).catch(() => []);
    const id = startedShell(dock ? dock.chosenShell() : chosen, shells);
    return { id, kind: shellKind(id) };
  },
  newSession() {
    if (!dock) { terminals.requestOpen?.(); return; }
    dock.newSession();
  },
};

let dock = null; // the mounted panel's handlers (one TerminalPanel at a time)
const pendingBeforeMount = [];

// What the server starts for a choice (backend/routers/terminal.py): the choice, when this folder
// offers it; none, the first of the list (a WSL folder's is bash in the distro); one that isn't
// there anymore, the system's own.
function startedShell(chosen, shells) {
  if (!shells.length || shells.some((s) => s.id === chosen)) return chosen;
  return ((chosen && shells.find((s) => s.id !== "wsl")) || shells[0]).id;
}

// Shell id/path → the command-line dialect a caller must speak.
function shellKind(id) {
  const name = (id || "").split(/[\\/]/).pop().toLowerCase().replace(/\.exe$/, "");
  if (!name) return /windows/i.test(navigator.userAgent) ? "powershell" : "posix";
  if (name === "pwsh" || name === "powershell") return "powershell";
  if (name === "cmd") return "cmd";
  return "posix"; // bash, zsh, sh, fish… and "wsl" (bash inside the distro)
}

// The tab's title: "<n>: <shell name>" — the dropdown's label when the shell is listed,
// else the file name without .exe ("1: bash", "2: PowerShell 7", "3: WSL (Ubuntu)").
function shortName(id, shells) {
  const resolved = id || shells[0]?.id || "";
  const listed = shells.find((s) => s.id === resolved);
  if (listed) return listed.label;
  return resolved.split(/[\\/]/).pop().replace(/\.exe$/i, "") || "shell";
}

// One xterm + its WebSocket. Mounted once per session (the shell is fixed for its
// life); `shown` drives the refits, `fontSize` follows Settings.
function TerminalSession({ id, shell, shown, fontSize, runtime, pending, onKeyDown }) {
  const containerRef = useRef(null);
  const termRef = useRef(null);
  const fitRef = useRef(null);
  const wsRef = useRef(null);

  useEffect(() => {
    if (!containerRef.current) return;
    const term = new window.Terminal({
      fontSize,
      fontFamily: "monospace",
      cursorBlink: true,
      theme: { background: "#0b0f14", foreground: "#cdd6e0", cursor: "#4fd1c5" },
    });
    const fit = new window.FitAddon.FitAddon();
    term.loadAddon(fit);
    // The dock's shortcuts and the terminal's own commands' keys are not for the shell.
    term.attachCustomKeyEventHandler((e) => !(e.type === "keydown" && onKeyDown(e)));
    term.open(containerRef.current);
    try { fit.fit(); } catch { /* opened hidden: fitted when shown */ }
    termRef.current = term;
    fitRef.current = fit;

    const proto = location.protocol === "https:" ? "wss" : "ws";
    const query = shell ? `?shell=${encodeURIComponent(shell)}` : "";
    const ws = new WebSocket(`${proto}://${location.host}/api/terminal/ws${query}`);
    ws.binaryType = "arraybuffer";
    wsRef.current = ws;

    const sendResize = () => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: "resize", cols: term.cols, rows: term.rows }));
      }
    };
    const entry = {
      term, ws, fit, queue: [],
      // Keystrokes and run() commands go as bytes; before the socket opens they wait.
      send(text) {
        if (ws.readyState === WebSocket.OPEN) ws.send(new TextEncoder().encode(text));
        else if (ws.readyState === WebSocket.CONNECTING) entry.queue.push(text);
      },
      refit() {
        try { fit.fit(); sendResize(); } catch { /* hidden: refitted when shown */ }
      },
    };
    runtime.set(id, entry);
    // run() may have queued commands for this session before it mounted.
    for (const text of pending.get(id) ?? []) entry.send(text);
    pending.delete(id);

    ws.onopen = () => {
      entry.refit();
      for (const text of entry.queue.splice(0)) ws.send(new TextEncoder().encode(text));
      if (containerRef.current?.offsetParent) term.focus();
    };
    ws.onmessage = (e) => {
      term.write(typeof e.data === "string" ? e.data : new Uint8Array(e.data));
    };
    // i18n.t, not the render's t: the handler outlives renders and should speak the
    // language current when the session ends.
    ws.onclose = () => term.write(`\r\n\x1b[90m${i18n.t("terminal.sessionEnded")}\x1b[0m\r\n`);

    term.onData((d) => entry.send(d));

    // The window and the panel's own resize handle (it dispatches "resize" when the drag
    // settles); the observer also catches the region growing with the window's layout.
    const onWinResize = () => { if (containerRef.current?.offsetParent) entry.refit(); };
    window.addEventListener("resize", onWinResize);
    const observer = typeof ResizeObserver === "function" ? new ResizeObserver(onWinResize) : null;
    observer?.observe(containerRef.current);

    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", onWinResize);
      runtime.delete(id);
      try { ws.close(); } catch { /* ignore */ }
      try { term.dispose(); } catch { /* ignore */ }
      termRef.current = null;
      fitRef.current = null;
      wsRef.current = null;
    };
  }, []);

  // Settings → the terminal's font size: the session goes on, refitted to the new cells.
  useEffect(() => {
    const term = termRef.current;
    if (!term || term.options.fontSize === fontSize) return;
    term.options.fontSize = fontSize;
    if (shown) runtime.get(id)?.refit();
  }, [fontSize]);

  // Refit whenever this session is displayed (it can't measure while display: none).
  useEffect(() => {
    if (!shown) return;
    queueMicrotask(() => {
      runtime.get(id)?.refit();
      termRef.current?.focus();
    });
  }, [shown]);

  return h("div", { className: `ce-terminal-body${shown ? "" : " ce-terminal-body-hidden"}`, ref: containerRef });
}

// isCommandKey(e): the key is the window's for the terminal itself (show/hide it, a new one), as
// Settings → Shortcuts has them now.
export function TerminalPanel({ visible, onClose, shell = "", onShellChange, fontSize = 13, isCommandKey }) {
  const { t } = useI18n();
  const [shells, setShells] = useState([]);
  const [sessions, setSessions] = useState([]); // [{ id, n, shell }]
  const [activeId, setActiveId] = useState(null);
  const runtime = useRef(new Map()).current; // session id → { term, ws, fit, send, refit }
  const counter = useRef(0);
  // Commands run() queued for a session it created, until that session's xterm mounts.
  const pendingBySession = useRef(new Map()).current;
  // Set when the last tab is closed: the panel is being hidden by onClose, so the
  // "shown with no session" effect must not start one meanwhile.
  const closedAll = useRef(false);
  const latest = useRef({}); // the render's values for the module-level handlers
  latest.current = { sessions, activeId, shell, visible, isCommandKey };

  useEffect(() => {
    let cancelled = false;
    fetch("/api/terminal/shells")
      .then((r) => r.json())
      .then((d) => { if (!cancelled) setShells(d.shells ?? []); })
      .catch(() => { /* dropdown just stays hidden */ });
    return () => { cancelled = true; };
  }, []);

  // A new tab, active at once, with the dropdown's shell. Returns the session id so
  // run() can queue a command for it before its socket opens.
  const newSession = useCallback((forShell = latest.current.shell) => {
    const id = `t${Date.now().toString(36)}-${++counter.current}`;
    latest.current.newest = id; // not in `sessions` until the next render — run() may need it now
    setSessions((list) => {
      const n = list.length ? Math.max(...list.map((s) => s.n)) + 1 : 1;
      return [...list, { id, n, shell: forShell }];
    });
    setActiveId(id);
    return id;
  }, []);

  const closeSession = useCallback((id) => {
    const { sessions: list, activeId: current } = latest.current;
    const rest = list.filter((s) => s.id !== id);
    setSessions(rest);
    if (current === id) {
      const idx = list.findIndex((s) => s.id === id);
      setActiveId(rest[Math.min(idx, rest.length - 1)]?.id ?? null);
    }
    if (!rest.length) { counter.current = 0; closedAll.current = true; onClose?.(); }
  }, [onClose]);

  // The dock's own shortcut, from the tabs or from inside an xterm: Ctrl+Shift+` opens
  // one more session (app.js owns the plain Ctrl+` toggle). True when handled.
  const onKeyDown = useCallback((e) => {
    if (e.ctrlKey && e.shiftKey && !e.altKey && (e.code === "Backquote" || e.key === "`" || e.key === "~")) {
      e.preventDefault();
      e.stopPropagation();
      newSession();
      return true;
    }
    return false;
  }, [newSession]);

  // Shown with no session (first opening, or after the last tab was closed): start one.
  useEffect(() => {
    if (!visible) { closedAll.current = false; return; }
    if (sessions.length === 0 && !closedAll.current) newSession();
  }, [visible, sessions.length]);

  // The module-level `terminals` API talks to the mounted dock through these.
  useEffect(() => {
    dock = {
      newSession: () => newSession(),
      run(command) {
        const { activeId: current, sessions: list, visible: shown, newest } = latest.current;
        // a session created in this same render (the dock just mounted and started one) is
        // not in `list` yet: use it instead of opening a second one
        const active = list.find((s) => s.id === current);
        const ended = active && runtime.get(current)?.ws.readyState >= WebSocket.CLOSING;
        const id = ended ? newSession(active.shell) : active ? current
          : newest && !list.some((s) => s.id === newest) ? newest : newSession();
        closedAll.current = false;
        if (!shown) terminals.requestOpen?.();
        const text = `${command}\r`;
        const entry = runtime.get(id);
        if (entry) entry.send(text);
        else (pendingBySession.get(id) ?? pendingBySession.set(id, []).get(id)).push(text);
      },
      chosenShell() { // as chosen, for the active session or the next one
        const { activeId: current, sessions: list, shell: next } = latest.current;
        return list.find((s) => s.id === current)?.shell ?? next;
      },
    };
    if (pendingBeforeMount.length) {
      for (const command of pendingBeforeMount.splice(0)) dock.run(command);
    }
    return () => { dock = null; };
  }, [newSession]);

  // From inside an xterm: also what app.js does by itself, once the event gets to the window.
  // xterm would keep the keys that mean something to a shell (Ctrl+J, F7…).
  const onTerminalKey = useCallback((e) => onKeyDown(e) || !!latest.current.isCommandKey?.(e), [onKeyDown]);

  const shellValue = shells.some((s) => s.id === shell) ? shell : shells[0]?.id;

  return h("div", { className: "ce-terminal-panel", onKeyDown },
    h("div", { className: "ce-terminal-header" },
      h("i", { className: "bi bi-terminal", title: t("terminal.title") }),
      h("div", { className: "ce-terminal-tabs", role: "tablist" },
        sessions.map((s) => h("div", {
          key: s.id,
          role: "tab",
          className: `ce-terminal-tab${s.id === activeId ? " ce-terminal-tab-active" : ""}`,
          "aria-selected": s.id === activeId ? "true" : "false",
          onClick: () => setActiveId(s.id),
          onAuxClick: (e) => { if (e.button === 1) closeSession(s.id); },
        },
          h("span", { className: "ce-terminal-tab-title" }, `${s.n}: ${shortName(s.shell, shells)}`),
          h("button", {
            type: "button",
            className: "ce-terminal-tab-close",
            title: t("terminal.closeSession"),
            "aria-label": t("terminal.closeSession"),
            onClick: (e) => { e.stopPropagation(); closeSession(s.id); },
          }, "×"),
        )),
        h(IconButton, {
          label: t("terminal.newSession"),
          title: t("terminal.newSession"),
          variant: "text",
          className: "ce-terminal-new",
          onClick: () => newSession(),
        }, h("i", { className: "bi bi-plus-lg" })),
      ),
      shells.length > 1 && h("select", {
        className: "ce-terminal-shell",
        title: t("terminal.shellTitle"),
        value: shellValue,
        onChange: (e) => onShellChange?.(e.target.value),
      }, shells.map((s) => h("option", { key: s.id, value: s.id }, s.label))),
      h("button", {
        type: "button",
        className: "ce-terminal-close",
        title: t("terminal.close"),
        onClick: onClose,
      }, "×"),
    ),
    sessions.map((s) => h(TerminalSession, {
      key: s.id,
      id: s.id,
      shell: s.shell,
      shown: visible && s.id === activeId,
      fontSize,
      runtime,
      pending: pendingBySession,
      onKeyDown: onTerminalKey,
    })),
  );
}
