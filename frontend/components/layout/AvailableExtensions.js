// Settings → Extensions → Available: what the extension sources have for this editor
// (backend/plugin_sources.py) — the company's Portal, signed in with the person's own user.
// Installing brings first what an extension requires; the editor loads them when it opens again.

import { h, useEffect, useState, useI18n } from "/dist/fluxaway.js";
import { Alert, Button, Spinner, TextField } from "/dist/fluxaway-components.js";
import { localized } from "./localized.js";

async function call(url, options, fallback) {
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : fallback);
  return data;
}

const json = (method, body) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

// Sign in to a source: its address, the person's user and password (the password goes to the
// source once; the key it gives stays with the editor).
function SignIn({ url: given = "", onDone, onCancel, toast }) {
  const { t } = useI18n();
  const [url, setUrl] = useState(given);
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await call("/api/plugins/sources", json("POST", { url, login, password }), t("layout.extSignInFailed"));
      onDone();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(false);
    }
  };
  return h("form", { className: "ce-ext-signin", onSubmit: submit },
    h(TextField, { label: t("layout.extSourceUrl"), help: t("layout.extSourceUrlHelp"), value: url, type: "url",
      required: true, onInput: (e) => setUrl(e.target.value) }),
    h("div", { className: "ce-ext-signin-row" },
      h(TextField, { label: t("layout.extSourceLogin"), value: login, required: true, autocomplete: "username",
        onInput: (e) => setLogin(e.target.value) }),
      h(TextField, { label: t("layout.extSourcePassword"), value: password, type: "password", required: true,
        autocomplete: "current-password", onInput: (e) => setPassword(e.target.value) }),
    ),
    h("div", { className: "ce-ext-actions" },
      h(Button, { variant: "contained", type: "submit", disabled: busy },
        busy ? h(Spinner, { size: "sm" }) : h("i", { className: "bi bi-box-arrow-in-right" }), ` ${t("layout.extSignIn")}`),
      onCancel && h(Button, { variant: "text", type: "button", onClick: onCancel, disabled: busy }, t("layout.cancel")),
    ),
  );
}

function Extension({ ext, busy, onInstall }) {
  const { t, locale } = useI18n();
  const action = {
    install: () => h(Button, { variant: "tonal", onClick: onInstall, disabled: !!busy },
      busy === ext.id ? h(Spinner, { size: "sm" }) : h("i", { className: "bi bi-download" }), ` ${t("layout.extInstall")}`),
    update: () => h(Button, { variant: "tonal", onClick: onInstall, disabled: !!busy },
      busy === ext.id ? h(Spinner, { size: "sm" }) : h("i", { className: "bi bi-arrow-up-circle" }),
      ` ${t("layout.extUpdate", { version: ext.version })}`),
    installed: () => h("span", { className: "ce-ext-badge" }, t("layout.extIsInstalled")),
    incompatible: () => h("span", { className: "ce-ext-muted" }, t("layout.extIncompatible", { versions: ext.fluxaCode })),
  }[ext.state] ?? (() => null);
  return h("li", { className: "ce-ext-item" },
    h("div", { className: "ce-ext-text" },
      h("div", { className: "ce-ext-name" },
        localized(ext.name, locale),
        ext.version && h("span", { className: "ce-ext-version" }, `v${ext.version}`),
        ext.installed && ext.state === "update"
          && h("span", { className: "ce-ext-version" }, t("layout.extHave", { version: ext.installed })),
      ),
      ext.description && h("div", { className: "ce-ext-desc" }, localized(ext.description, locale)),
      ext.requires.length > 0 && h("div", { className: "ce-ext-desc" }, t("layout.extRequires", { list: ext.requires.join(", ") })),
    ),
    action(),
  );
}

export function AvailableExtensions({ toast }) {
  const { t } = useI18n();
  const [sources, setSources] = useState(null); // GET /api/plugins/available
  const [portalNote, setPortalNote] = useState(null); // why that Portal didn't take this editor by itself
  const [portal, setPortal] = useState(""); // the company's, by its vault's word, not signed in to yet
  const [adding, setAdding] = useState(null); // the sign-in form: { url } — a new source, or one again
  const [busy, setBusy] = useState(null);
  const [installed, setInstalled] = useState([]); // installed now: open the editor again to load them

  const load = () => call("/api/plugins/available", {}, t("layout.extAvailableFailed"))
    .then((data) => { setPortal(data.portal ?? ""); setPortalNote(data.portalNote ?? null); setSources(data.sources); })
    .catch((err) => { setSources([]); toast.error(err.message); });
  useEffect(() => { load(); }, []);

  const install = (source, ext) => async () => {
    setBusy(ext.id);
    try {
      const data = await call(`/api/plugins/available/${encodeURIComponent(source.id)}/${encodeURIComponent(ext.id)}`,
        { method: "POST" }, t("layout.extInstallFailed"));
      setInstalled((was) => [...new Set([...was, ...data.installed.map((x) => x.id)])]);
      await load();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(null);
    }
  };

  const signOut = (source) => async () => {
    setBusy(source.id);
    try {
      await call(`/api/plugins/sources/${encodeURIComponent(source.id)}`, { method: "DELETE" }, t("layout.extSignInFailed"));
      await load();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(null);
    }
  };

  if (sources === null) return h(Spinner, null);
  const signedIn = () => { setAdding(null); load(); };
  return h("div", { className: "ce-ext" },
    installed.length > 0 && h("div", { className: "ce-ext-note" }, t("layout.extInstalledMany", { list: installed.join(", ") })),
    portalNote && h(Alert, { variant: "warning" }, portalNote),
    sources.length === 0 && !adding && h("p", { className: "ce-ext-empty" }, t("layout.extNoSources")),
    sources.map((source) => h("section", { key: source.id, className: "ce-ext-source" },
      h("div", { className: "ce-ext-source-head" },
        h("div", { className: "ce-ext-text" },
          h("div", { className: "ce-ext-name" }, h("i", { className: "bi bi-shop" }), source.name),
          h("div", { className: "ce-ext-desc" },
            source.url, source.user?.name && ` · ${t("layout.extSignedInAs", { name: source.user.name })}`),
        ),
        // the Portal by the vault's word comes and goes with it: there is no login to leave
        source.byVault ? h("span", { className: "ce-ext-muted" }, t("layout.extByVault"))
          : h(Button, { variant: "text", onClick: signOut(source), disabled: !!busy }, t("layout.extSignOut")),
      ),
      source.error && h(Alert, { variant: "warning" }, source.error,
        !source.byVault && h(Button, { variant: "text", onClick: () => setAdding({ url: source.url }) }, t("layout.extSignInAgain"))),
      !source.error && source.extensions.length === 0 && h("p", { className: "ce-ext-empty" }, t("layout.extSourceEmpty")),
      source.extensions.length > 0 && h("ul", { className: "ce-ext-list" },
        source.extensions.map((ext) => h(Extension, { key: ext.id, ext, busy, onInstall: install(source, ext) }))),
    )),
    adding || sources.length === 0
      ? h(SignIn, { key: adding?.url ?? `new ${portal}`, url: adding?.url ?? portal, toast, onDone: signedIn,
        onCancel: sources.length ? () => setAdding(null) : null })
      : h("div", { className: "ce-ext-actions" },
        h(Button, { variant: "tonal", onClick: () => setAdding({ url: portal }), disabled: !!busy },
          h("i", { className: "bi bi-plus-lg" }), ` ${t("layout.extAddSource")}`)),
  );
}
