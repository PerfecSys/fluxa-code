// An editor served to browsers from a company's server (backend/access.py): this browser signs
// in through the vault before anything else — the page shows a short code, the vault's own page
// opens in another tab, and the person approves it there with their account. Nothing is typed
// here: extensions run in this page. An editor with no vault signs in by a password of the
// machine's file instead (access.method "password"): the one form typed here. The same form
// signs a person's own editor in to the server its assistants run on (access.remote). That
// server says which of the two it is; until it does, the page says it wasn't reached.

import { h, useEffect, useRef, useState, useI18n } from "/dist/fluxaway.js";
import { Alert, Button, Spinner, TextField } from "/dist/fluxaway-components.js";

async function call(path) {
  const res = await fetch(`/api/access${path}`, { method: "POST" });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(typeof data.detail === "string" ? data.detail : ""), { status: res.status });
  return data;
}

const RETRY = 5000; // ms between the page's own questions to a server that didn't answer

// From here on, a call of the editor answered "sign in" (401) may mean this browser's session
// ended — it ran out, or the vault no longer takes the editor's key —, or that the vault names
// another server for the assistants (access.offer: Company.js): `then` runs, once. The editor is
// asked first, since an extension answers 401 for reasons of its own.
export function signedOutMeans(then) {
  const plain = window.fetch.bind(window);
  let asking = false;
  let told = false;
  window.fetch = async (...args) => {
    const res = await plain(...args);
    if (res.status === 401 && !asking && !told) {
      asking = true;
      plain("/api/access").then((r) => r.json())
        .then((access) => {
          if (access.offer || ((access.served || access.remote) && !access.signedIn)) { told = true; then(access); }
        })
        .catch(() => {})
        .finally(() => { asking = false; });
    }
    return res;
  };
}

// The way on without the assistants' server, where the vault named it and not the machine's file
// (backend/company.py): a server that is down, or one the person can't get in to, doesn't keep
// them out of their own editor. Until it opens again, the assistants run on this machine.
function NotNow() {
  const { t } = useI18n();
  const skip = () => fetch("/api/company/skip", { method: "POST" }).finally(() => location.reload());
  return h("div", { className: "ce-access-skip" },
    h(Button, { variant: "text", onClick: skip }, t("company.skip")),
    h("p", { className: "ce-settings-hint" }, t("company.skipAbout")));
}

// `remote`: the server this machine's assistants run on (backend/remote.py) — the editor is the
// person's own, on their machine, and what it signs in to is that server.
// `otherWay`: the server no longer signs in this way — it is asked how it does.
function PasswordSignIn({ remote, optional, said, otherWay }) {
  const { t } = useI18n();
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(said);

  const enter = async () => {
    setBusy(true);
    setNote(null);
    try {
      const res = await fetch("/api/access/login", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ user, password }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.status === "approved") return location.reload(); // in: the editor itself now
      if (remote && res.status === 404 && await otherWay(data.detail)) return undefined; // another screen took over
      setNote(res.ok ? t("access.wrongPassword") : (typeof data.detail === "string" ? data.detail : t("access.failedHere")));
      setPassword("");
    } catch {
      setNote(t("access.failedHere"));
    } finally {
      setBusy(false);
    }
    return undefined;
  };
  const onKeyDown = (e) => { if (e.key === "Enter" && user && password) { e.preventDefault(); enter(); } };

  return h("div", { className: "ce-vault-gate ce-access", role: "main" },
    h("div", { className: "ce-vault-gate-box" },
      h("h1", { className: "ce-vault-gate-title" }, h("i", { className: "bi bi-shield-lock" }), ` ${t("access.passwordTitle")}`),
      h("p", { className: "ce-settings-hint" },
        remote ? t("access.remoteAbout", { server: remote }) : t("access.passwordAbout")),
      note && h(Alert, { variant: "warning" }, note),
      h(TextField, { label: t("access.user"), value: user, autocomplete: "username", spellcheck: "false",
        disabled: busy, onInput: (e) => setUser(e.target.value), onKeyDown }),
      h(TextField, { label: t("access.password"), type: "password", value: password, autocomplete: "current-password",
        disabled: busy, onInput: (e) => setPassword(e.target.value), onKeyDown }),
      h("div", { className: "ce-ext-actions" },
        h(Button, { variant: "contained", onClick: enter, disabled: busy || !user || !password },
          busy ? h(Spinner, { size: "sm" }) : h("i", { className: "bi bi-box-arrow-in-right" }), ` ${t("access.signIn")}`)),
      optional && h(NotNow, null),
    ),
  );
}

export function AccessSignIn({ access: first }) {
  const [{ access, said }, setNow] = useState({ access: first, said: null });

  // How one signs in, asked again. Answers whether it is another way than the one on the screen:
  // that way's takes over, with `why` on it.
  const again = async (why = null) => {
    const now = await fetch("/api/access").then((r) => r.json()).catch(() => null);
    if (!now) return false; // the editor itself didn't answer: the screen stays
    if (now.signedIn || now.link || now.offer || !(now.served || now.remote)) { location.reload(); return true; }
    if (now.method === access.method) return false;
    setNow({ access: now, said: why });
    return true;
  };

  if (access.remote && !access.method) return h(SilentServer, { server: access.remote, optional: access.optional, again });
  if (access.method === "password") return h(PasswordSignIn, { remote: access.remote, optional: access.optional, said, otherWay: again });
  return h(VaultSignIn, { access, said, otherWay: again });
}

// The server didn't say how one signs in to it — the network, the VPN, the server itself: the
// page asks again by itself, and when the person says so.
function SilentServer({ server, optional, again }) {
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  const asking = useRef(null); // one question at a time: the person's joins the page's own
  const ask = () => (asking.current ??= again().finally(() => { asking.current = null; }));

  useEffect(() => {
    let alive = true;
    let timer = null;
    const later = () => { timer = setTimeout(() => ask().then(() => { if (alive) later(); }), RETRY); };
    later();
    return () => { alive = false; clearTimeout(timer); };
  }, []);

  const tryAgain = async () => {
    setBusy(true);
    if (!await ask()) setBusy(false); // answered: this screen is gone
  };

  return h("div", { className: "ce-vault-gate ce-access", role: "main" },
    h("div", { className: "ce-vault-gate-box" },
      h("h1", { className: "ce-vault-gate-title" }, h("i", { className: "bi bi-wifi-off" }), ` ${t("access.silentTitle")}`),
      h("p", { className: "ce-settings-hint" }, t("access.silentAbout", { server })),
      h("p", { className: "ce-settings-hint" }, t("access.silentAgain")),
      h("div", { className: "ce-ext-actions" },
        h(Button, { variant: "contained", onClick: tryAgain, disabled: busy },
          busy ? h(Spinner, { size: "sm" }) : h("i", { className: "bi bi-arrow-clockwise" }), ` ${t("access.tryAgain")}`)),
      optional && h(NotNow, null),
    ),
  );
}

function VaultSignIn({ access, said, otherWay }) {
  const { t } = useI18n();
  const [pending, setPending] = useState(access.pending ?? null); // { userCode, verificationUrl, interval }
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(said); // why the last request got nobody in

  // While a request is under way, ask whether the person decided — every `interval` seconds.
  useEffect(() => {
    if (!pending) return undefined;
    let alive = true;
    let timer = null;
    const again = () => { timer = setTimeout(ask, pending.interval * 1000); };
    const ask = async () => {
      try {
        const { status } = await call("/poll");
        if (!alive) return;
        if (status === "pending") return again();
        if (status === "approved") return location.reload(); // in: the editor itself now
        setPending(null);
        setNote(t(`access.${status === "none" ? "expired" : status}`));
      } catch {
        if (alive) again(); // the vault may come back
      }
      return undefined;
    };
    again();
    return () => { alive = false; clearTimeout(timer); };
  }, [pending?.userCode]);

  const start = async () => {
    setBusy(true);
    setNote(null);
    try {
      setPending(await call("/start"));
    } catch (err) {
      if (access.remote && err.status === 404 && await otherWay(err.message)) return; // another screen took over
      setNote(err.message || t("access.failed"));
    } finally {
      setBusy(false);
    }
  };

  const cancel = () => call("/cancel").catch(() => null).then(() => setPending(null));

  return h("div", { className: "ce-vault-gate ce-access", role: "main" },
    h("div", { className: "ce-vault-gate-box" },
      h("h1", { className: "ce-vault-gate-title" }, h("i", { className: "bi bi-shield-lock" }), ` ${t("access.title")}`),
      h("p", { className: "ce-settings-hint" }, access.remote
        ? t("access.remoteVaultAbout", { vault: access.vault, server: access.remote })
        : t("access.about", { vault: access.vault })),
      note && h(Alert, { variant: "warning" }, note),
      pending
        ? h("div", { className: "ce-vault-pairing", role: "status" },
          h("div", { className: "ce-vault-code-label" }, t("settings.vault.codeTitle")),
          h("code", { className: "ce-vault-code" }, pending.userCode),
          h("p", { className: "ce-settings-hint" }, t("access.codeHelp")),
          h("a", { className: "ce-vault-url", href: pending.verificationUrl, target: "_blank",
            rel: "noopener noreferrer" }, pending.verificationUrl),
          h("div", { className: "ce-vault-waiting" }, h(Spinner, { size: "sm" }), t("settings.vault.waiting")),
          h("div", { className: "ce-ext-actions" },
            h(Button, { variant: "text", onClick: cancel }, t("settings.vault.cancel"))),
        )
        : h("div", { className: "ce-ext-actions" },
          h(Button, { variant: "contained", onClick: start, disabled: busy },
            busy ? h(Spinner, { size: "sm" }) : h("i", { className: "bi bi-box-arrow-in-right" }), ` ${t("access.signIn")}`)),
      access.optional && h(NotNow, null),
    ),
  );
}
