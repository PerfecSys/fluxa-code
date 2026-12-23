// Settings → Vault: this editor connected to the company's vault (backend/vault.py), which
// keeps the database connections and decides who reaches each one. The vault's password is
// never typed here — extensions run in this window: the editor shows a code, opens the vault
// in the system's browser, and waits for the person to approve the connection there.

import { h, useEffect, useState, useI18n } from "/dist/fluxaway.js";
import { Alert, Button, Spinner, TextField } from "/dist/fluxaway-components.js";

// What the extensions listen to (the Bancos panel reads its connections again)
export const VAULT_EVENT = "ce-vault-changed";

async function call(url, options, fallback) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : fallback);
  return data;
}

const json = (method, body) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const changed = () => window.dispatchEvent(new CustomEvent(VAULT_EVENT));

// What the company's policy sets for this editor, a line for each rule in force. Shown only
// where some rule holds: a vault whose company left the editor governance off gives the
// connections and no policy (backend/vault.py), and then there is nothing to say of one —
// unless the machine's own file closes something here.
function Policy({ policy, managed }) {
  const { t } = useI18n();
  if (!policy?.known) return h("p", { className: "ce-settings-hint" }, t("settings.vault.policyUnknown"));
  const lines = [
    policy.blocked_extensions.length > 0 && t("settings.vault.ruleBlocked", { list: policy.blocked_extensions.join(", ") }),
    policy.assistant_connections === "vault" && t("settings.vault.ruleVaultOnly"),
    policy.assistant_reads_ask && t("settings.vault.ruleAsk"),
    policy.assistant_max_rows > 0 && t("settings.vault.ruleMaxRows", { count: policy.assistant_max_rows }),
    // the person's own: closed by the policy or by the machine's file (the strictest of the two)
    policy.terminal_blocked && t("settings.vault.ruleNoTerminal"),
    policy.install_blocked && t("settings.vault.ruleNoInstall"),
    managed?.workspace && t("settings.vault.ruleFolder", { path: managed.workspace }),
  ].filter(Boolean);
  const own = policy.sources.filter((s) => s !== "default");
  const machines = !policy.governed || policy.sources.includes("machine"); // not the vault's: this machine's file
  return h("section", { className: "ce-vault-policy" },
    h("h3", { className: "ce-settings-group-title" }, t("settings.vault.policyTitle")),
    lines.length === 0 ? h("p", { className: "ce-settings-hint" }, t("settings.vault.ruleNone"))
      : h("ul", { className: "ce-vault-rules" }, lines.map((line) => h("li", { key: line }, line))),
    h("p", { className: "ce-settings-hint" },
      machines ? t("settings.vault.policyMachine")
        : own.length ? t("settings.vault.policyGroups", { list: own.join(", ") }) : t("settings.vault.policyDefault")),
  );
}

// What the company wrote in its vault for the AI assistants — how something is done there —, by
// name and what each skill is for (backend/vault.py: skills()). The assistants get them through a
// tool of the editor itself and read a skill's text when what they were asked is covered by one;
// here the person sees which ones there are.
function Skills({ skills }) {
  const { t } = useI18n();
  return h("section", { className: "ce-vault-skills" },
    h("h3", { className: "ce-settings-group-title" }, t("settings.vault.skillsTitle")),
    h("ul", { className: "ce-vault-rules ce-vault-skill-list" }, skills.map((skill) => h("li", { key: skill.name },
      h("code", null, skill.name), ` — ${skill.description}`))),
    h("p", { className: "ce-settings-hint" }, t("settings.vault.skillsAbout")),
  );
}

// The company's servers this editor uses, by its vault's word and the person's yes
// (backend/company.py) — nothing where there is none.
function Servers() {
  const { t } = useI18n();
  const [servers, setServers] = useState(null);
  useEffect(() => {
    call("/api/company", {}, "").then(setServers).catch(() => {});
  }, []);
  if (!servers?.portal && !servers?.assistants) return null;
  return h("section", { className: "ce-vault-servers" },
    h("h3", { className: "ce-settings-group-title" }, t("company.serversTitle")),
    h("ul", { className: "ce-vault-rules" },
      servers.portal && h("li", null, `${t("company.portal")}: ${servers.portal}`),
      servers.assistants && h("li", null, `${t("company.assistants")}: ${servers.assistants}`)),
  );
}

// The whole window, while the machine asks for a vault and nobody connected (app.js): the
// connection alone. Connected, the editor opens again — with the extensions the policy lets.
export function VaultGate({ toast }) {
  const { t } = useI18n();
  useEffect(() => {
    const opened = () => location.reload();
    window.addEventListener(VAULT_EVENT, opened);
    return () => window.removeEventListener(VAULT_EVENT, opened);
  }, []);
  return h("div", { className: "ce-vault-gate", role: "dialog", ariaModal: "true", ariaLabel: t("settings.vault.gateTitle") },
    h("div", { className: "ce-vault-gate-box" },
      h("h1", { className: "ce-vault-gate-title" }, h("i", { className: "bi bi-shield-lock" }), ` ${t("settings.vault.gateTitle")}`),
      h(VaultSettings, { toast }),
    ),
  );
}

// While a request to connect is under way ({ userCode, verificationUrl, interval, opened }), asks
// whether the person decided — every `interval` seconds. decided(answer) gets the answer that
// ends it: { status: "approved" | "none" | "denied" | "expired", … }.
export function usePairing(pairing, decided) {
  const { t } = useI18n();
  useEffect(() => {
    if (!pairing) return undefined;
    let alive = true;
    let timer = null;
    const ask = async () => {
      try {
        const answer = await call("/api/vault/pair/poll", { method: "POST" }, t("settings.vault.failed"));
        if (!alive) return;
        if (answer.status === "pending") timer = setTimeout(ask, pairing.interval * 1000);
        else decided(answer);
      } catch {
        if (alive) timer = setTimeout(ask, pairing.interval * 1000); // the vault may come back
      }
    };
    timer = setTimeout(ask, pairing.interval * 1000);
    return () => { alive = false; clearTimeout(timer); };
  }, [pairing?.userCode]);
}

// The code to check at the vault, while the person decides there.
export function PairingCode({ pairing, onCancel, onError }) {
  const { t } = useI18n();
  const openAgain = () => call("/api/vault/open", { method: "POST" }, t("settings.vault.failed"))
    .catch((err) => onError(err.message));
  return h("div", { className: "ce-vault-pairing", role: "status" },
    h("div", { className: "ce-vault-code-label" }, t("settings.vault.codeTitle")),
    h("code", { className: "ce-vault-code" }, pairing.userCode),
    h("p", { className: "ce-settings-hint" },
      t(pairing.opened === false ? "settings.vault.codeHelpManual" : "settings.vault.codeHelp")),
    // no browser the server could call (an editor served on the web, a machine with no opener):
    // the address is a link — this window's own way out to the vault's page
    pairing.opened === false && h("a", { className: "ce-vault-url", href: pairing.verificationUrl,
      target: "_blank", rel: "noopener noreferrer" }, pairing.verificationUrl),
    h("div", { className: "ce-vault-waiting" }, h(Spinner, { size: "sm" }), t("settings.vault.waiting")),
    h("div", { className: "ce-ext-actions" },
      h(Button, { variant: "tonal", onClick: openAgain },
        h("i", { className: "bi bi-box-arrow-up-right" }), ` ${t("settings.vault.openAgain")}`),
      h(Button, { variant: "text", onClick: onCancel }, t("settings.vault.cancel")),
    ),
  );
}

export function VaultSettings({ toast }) {
  const { t, locale } = useI18n();
  const [state, setState] = useState(null); // GET /api/vault: { url, connected, user, editor, pairing }
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(null); // why the last request ended without a connection

  // On opening, the vault says whether this editor's key still stands (a key it refuses is
  // forgotten); out of reach, what the editor has kept is shown as it is.
  useEffect(() => {
    let alive = true;
    const show = (data) => { if (alive) { setState(data); setUrl(data.url ?? ""); } };
    call("/api/vault", {}, t("settings.vault.failed"))
      .then((data) => {
        show(data);
        if (data.connected) return call("/api/vault/check", {}, t("settings.vault.failed")).then((checked) => {
          show({ ...checked, pairing: data.pairing });
          if (!checked.connected) changed();
        });
        return null;
      })
      .catch((err) => { if (alive) { setState((was) => was ?? { connected: false }); toast.error(err.message); } });
    return () => { alive = false; };
  }, []);

  const pairing = state?.pairing ?? null;
  usePairing(pairing, ({ status, ...rest }) => {
    if (status === "approved" || status === "none") {
      setState({ ...rest, pairing: null });
      if (rest.connected) {
        toast.success(t("settings.vault.connected"));
        changed();
      }
    } else {
      setState((was) => ({ ...was, pairing: null }));
      setNote(t(status === "denied" ? "settings.vault.denied" : "settings.vault.expired"));
    }
  });

  const connect = async (e) => {
    e.preventDefault();
    setBusy(true);
    setNote(null);
    try {
      const asked = await call("/api/vault/pair", json("POST", { url }), t("settings.vault.failed"));
      setState((was) => ({ ...was, pairing: asked }));
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(false);
    }
  };

  const cancel = () => call("/api/vault/pair", { method: "DELETE" }, t("settings.vault.failed"))
    .catch(() => null)
    .then(() => setState((was) => ({ ...was, pairing: null })));

  const disconnect = async () => {
    setBusy(true);
    try {
      setState(await call("/api/vault", { method: "DELETE" }, t("settings.vault.failed")));
      toast.success(t("settings.vault.disconnected"));
      changed();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(false);
    }
  };

  // An editor served to browsers (backend/access.py): its connection to the vault is the
  // person's sign-in — what they end here is this browser's session.
  const served = !!state?.managed?.server;
  const signOut = () => fetch("/api/access/logout", { method: "POST" }).finally(() => location.reload());

  if (state === null) return h(Spinner, null);

  // Whether any rule holds here: the vault's (its company turned the governance on) or the
  // machine's file's — else the connection is all there is to show.
  const ruled = !!state.policy && (state.policy.governed || state.policy.terminal_blocked
    || state.policy.install_blocked || !!state.managed?.workspace);

  const until = (value) => {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat(locale, { dateStyle: "medium" }).format(date);
  };

  return h("div", { className: "ce-settings-groups ce-vault" },
    h("p", { className: "ce-settings-hint" }, t("settings.vault.about")),
    state.connected && h("div", { className: "ce-vault-card" },
      h("i", { className: "bi bi-shield-lock ce-vault-icon" }),
      h("div", { className: "ce-vault-text" },
        h("div", { className: "ce-vault-name" }, state.user?.name || state.user?.email || state.url),
        h("div", { className: "ce-vault-desc" }, [state.user?.email, state.url].filter(Boolean).join(" · ")),
        state.editor?.name && h("div", { className: "ce-vault-desc" },
          t("settings.vault.editor", { name: state.editor.name, date: until(state.editor.expires_at) })),
      ),
      served ? h(Button, { variant: "text", onClick: signOut }, t("access.signOut"))
        : h(Button, { variant: "text", onClick: disconnect, disabled: busy }, t("settings.vault.disconnect")),
    ),
    served && h("p", { className: "ce-settings-hint" }, t("settings.vault.served")),
    state.connected && !served && h(Servers, null),
    state.connected && ruled && h(Policy, { policy: state.policy, managed: state.managed }),
    state.connected && state.skills?.length > 0 && h(Skills, { skills: state.skills }),
    !state.connected && pairing && h(PairingCode, { pairing, onCancel: cancel, onError: toast.error }),
    !state.connected && !pairing && h("form", { className: "ce-ext-signin", onSubmit: connect },
      note && h(Alert, { variant: "warning" }, note),
      // the machine's administrator set the vault (backend/vault.py's managed()): it isn't typed
      h(TextField, { label: t("settings.vault.url"), value: state.managed ? state.managed.url : url, type: "url",
        help: t(state.managed ? "settings.vault.urlManaged" : "settings.vault.urlHelp"), readOnly: !!state.managed,
        placeholder: "https://cofre.suaempresa.com.br", required: true, onInput: (e) => setUrl(e.target.value) }),
      h("div", { className: "ce-ext-actions" },
        h(Button, { variant: "contained", type: "submit", disabled: busy },
          busy ? h(Spinner, { size: "sm" }) : h("i", { className: "bi bi-plug" }), ` ${t("settings.vault.connect")}`),
      ),
    ),
  );
}
