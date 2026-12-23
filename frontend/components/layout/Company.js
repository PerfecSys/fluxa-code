// The editor linked to the company with one click (backend/company.py): the screens that ask the
// person before anything happens. LinkGate: the editor was opened by a link, which any site can
// make — the vault's address in it, to check. ServersGate: the servers that vault names for this
// person. ChooseGate: once that Portal is known, what the person wants of it
// (backend/plugin_sources.py: choose()). Each is the whole window (as the vault's gate is), and
// ends by opening it again.

import { h, useEffect, useState, useI18n } from "/dist/fluxaway.js";
import { Alert, Button, Checkbox, Spinner } from "/dist/fluxaway-components.js";
import { localized } from "./localized.js";
import { restartEditor, useCanRestart } from "./restart.js";
import { PairingCode, usePairing } from "./VaultSettings.js";

export const OFFER_EVENT = "ce-company-offer"; // detail: the offer (GET /api/access)

async function call(path, method = "POST", body = undefined) {
  const res = await fetch(`/api/company${path}`, body === undefined ? { method }
    : { method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(typeof data.detail === "string" ? data.detail : ""), { status: res.status });
  return data;
}

function Gate({ icon, title, children }) {
  return h("div", { className: "ce-vault-gate ce-company", role: "main" },
    h("div", { className: "ce-vault-gate-box" },
      h("h1", { className: "ce-vault-gate-title" }, h("i", { className: `bi ${icon}` }), ` ${title}`),
      children));
}

function Address({ label, value }) {
  return h("div", { className: "ce-company-address" },
    h("div", { className: "ce-vault-code-label" }, label),
    h("code", null, value));
}

export function LinkGate({ link }) {
  const { t } = useI18n();
  const [pairing, setPairing] = useState(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(null);

  usePairing(pairing, ({ status }) => {
    if (status === "approved") return location.reload(); // connected: what that vault names comes next
    setPairing(null);
    setNote(t(status === "denied" ? "settings.vault.denied" : "settings.vault.expired"));
    return undefined;
  });

  const accept = async () => {
    setBusy(true);
    setNote(null);
    try {
      setPairing(await call("/link"));
    } catch (err) {
      setNote(err.message || t("settings.vault.failed"));
    } finally {
      setBusy(false);
    }
  };
  // The link is let go, and the request under way with it: the editor opens as it was.
  const leave = () => Promise.allSettled([
    fetch("/api/vault/pair", { method: "DELETE" }), call("/link", "DELETE"),
  ]).then(() => location.reload());

  if (link.refused) {
    return h(Gate, { icon: "bi-shield-exclamation", title: t("company.linkRefusedTitle") },
      h("p", { className: "ce-settings-hint" },
        t(link.refused === "managed" ? "company.linkManaged" : "company.linkBad")),
      link.vault && h(Address, { label: t("company.linkVault"), value: link.vault }),
      link.managed && h(Address, { label: t("company.linkMachines"), value: link.managed }),
      h("div", { className: "ce-ext-actions" },
        h(Button, { variant: "contained", onClick: leave }, t("company.openEditor"))));
  }
  return h(Gate, { icon: "bi-shield-lock", title: t("company.linkTitle") },
    link.connected && h(Alert, { variant: "warning" }, t("company.linkOther")),
    link.connected && h(Address, { label: t("company.linkNow"), value: link.connected }),
    h(Address, { label: t(link.connected ? "company.linkNew" : "company.linkVault"), value: link.vault }),
    !pairing && h("p", { className: "ce-settings-hint" }, t("company.linkAbout")),
    note && h(Alert, { variant: "warning" }, note),
    pairing ? h(PairingCode, { pairing, onCancel: leave, onError: setNote })
      : h("div", { className: "ce-ext-actions" },
        h(Button, { variant: "contained", onClick: accept, disabled: busy },
          busy ? h(Spinner, { size: "sm" }) : h("i", { className: "bi bi-plug" }), ` ${t("company.linkYes")}`),
        h(Button, { variant: "text", onClick: leave, disabled: busy }, t("company.linkNo"))),
  );
}

export function ServersGate({ offer: first }) {
  const { t } = useI18n();
  const [offer, setOffer] = useState(first);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(null);

  const answer = (path, body) => async () => {
    setBusy(true);
    setNote(null);
    try {
      await call(path, "POST", body);
      location.reload();
    } catch (err) {
      const now = err.status === 409 ? await call("", "GET").catch(() => null) : null;
      if (now && !now.offer) { location.reload(); return; } // answered in another window
      if (now) setOffer(now.offer); // it changed while this one was on the screen
      setNote(err.message || t("settings.vault.failed"));
      setBusy(false);
    }
  };

  const moved = offer.assistants !== null && !!offer.before;
  return h(Gate, { icon: "bi-hdd-network", title: t(moved ? "company.serversChanged" : "company.serversOffer") },
    h("p", { className: "ce-settings-hint" }, t("company.serversBy", { vault: offer.vault })),
    note && h(Alert, { variant: "warning" }, note),
    offer.portal && h(Address, { label: t("company.portalFrom"), value: offer.portal }),
    moved && h(Address, { label: t("company.assistantsBefore"), value: offer.before }),
    offer.assistants && h(Address, { label: t(moved ? "company.assistantsNow" : "company.assistantsAt"), value: offer.assistants }),
    offer.assistants && h("p", { className: "ce-settings-hint" },
      t("company.assistantsAbout"), !moved && ` ${t("company.assistantsLeave")}`),
    offer.assistants === "" && h(Alert, { variant: "warning" }, t("company.assistantsGone")),
    h("div", { className: "ce-ext-actions" },
      h(Button, { variant: "contained", disabled: busy,
        onClick: answer("/confirm", { portal: offer.portal, assistants: offer.assistants }) },
      busy ? h(Spinner, { size: "sm" }) : h("i", { className: "bi bi-check-lg" }), ` ${t("company.serversYes")}`),
      h(Button, { variant: "text", disabled: busy, onClick: answer("/skip") }, t("company.skip"))),
    offer.assistants !== null && h("p", { className: "ce-settings-hint" }, t("company.skipAbout")),
  );
}

async function plugins(path, method = "GET") {
  const res = await fetch(`/api/plugins/${path}`, { method });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "");
  return data;
}

// The extensions of the company's Portal, to check the wanted ones and install them all at once: the
// editor opens again a single time. Shown once — nothing checked and "Not now" are answers too.
export function ChooseGate({ choose }) {
  const { t, locale } = useI18n();
  const [list, setList] = useState(null); // GET /api/plugins/prepare
  const [wanted, setWanted] = useState([]);
  const [now, setNow] = useState(null); // the extension being installed
  const [done, setDone] = useState([]);
  const [failed, setFailed] = useState([]); // [{ name, why }]
  const [note, setNote] = useState(null);
  const canRestart = useCanRestart();

  const open = () => plugins("prepare", "POST").catch(() => null).then(() => location.reload());
  const read = () => {
    setNote(null);
    setList(null);
    plugins("prepare").then((found) => {
      if (!found.note && !found.extensions.length) return open(); // nothing to choose from: the editor
      setList(found);
      setNote(found.note);
      setWanted(found.extensions.filter((e) => e.recommended).map((e) => e.id));
      return undefined;
    }).catch((err) => { setList({ extensions: [] }); setNote(err.message || t("layout.extAvailableFailed")); });
  };
  useEffect(() => { if (!choose.blocked) read(); }, []);

  const name = (ext) => localized(ext.name, locale);
  const install = async () => {
    const [ok, bad] = [[], []];
    for (const ext of list.extensions.filter((e) => wanted.includes(e.id))) {
      setNow(ext);
      try {
        await plugins(`available/${encodeURIComponent(list.source.id)}/${encodeURIComponent(ext.id)}`, "POST");
        ok.push(name(ext));
      } catch (err) {
        bad.push({ name: name(ext), why: err.message || t("layout.extInstallFailed") });
      }
    }
    setNow(null);
    setFailed(bad);
    setDone(ok);
    if (ok.length) await plugins("prepare", "POST").catch(() => null);
  };
  const restart = () => restartEditor().catch((err) => setNote(err.message || t("company.restartByHand")));
  const toggle = (id) => () => setWanted((was) => (was.includes(id) ? was.filter((x) => x !== id) : [...was, id]));

  if (choose.blocked) {
    return h(Gate, { icon: "bi-puzzle", title: t("company.chooseTitle") },
      h("p", { className: "ce-settings-hint" }, t("company.chooseBlocked")),
      h("div", { className: "ce-ext-actions" },
        h(Button, { variant: "contained", onClick: open }, t("company.openEditor"))));
  }
  if (done.length) {
    return h(Gate, { icon: "bi-check2-circle", title: t("company.chooseDone") },
      h("p", { className: "ce-settings-hint" }, t("company.chooseInstalled", { list: done.join(", ") })),
      failed.map((f) => h(Alert, { key: f.name, variant: "warning" }, `${f.name}: ${f.why}`)),
      note && h(Alert, { variant: "warning" }, note),
      canRestart === false && h("p", { className: "ce-settings-hint" }, t("company.restartByHand")),
      canRestart && h("div", { className: "ce-ext-actions" },
        h(Button, { variant: "contained", onClick: restart },
          h("i", { className: "bi bi-arrow-clockwise" }), ` ${t("company.restart")}`)));
  }
  return h(Gate, { icon: "bi-puzzle", title: t("company.chooseTitle") },
    h(Address, { label: t("company.portalFrom"), value: choose.portal }),
    list === null && h(Spinner, null),
    note && h(Alert, { variant: "warning" }, note),
    failed.map((f) => h(Alert, { key: f.name, variant: "warning" }, `${f.name}: ${f.why}`)),
    !!list?.extensions.length && h("p", { className: "ce-settings-hint" }, t("company.chooseAbout")),
    !!list?.extensions.length && h("ul", { className: "ce-company-list" },
      list.extensions.map((ext) => h("li", { key: ext.id },
        h(Checkbox, { label: `${name(ext)} ${ext.version}`, checked: wanted.includes(ext.id), disabled: !!now,
          onChange: toggle(ext.id) }),
        ext.description && h("div", { className: "ce-ext-desc" }, localized(ext.description, locale)),
        ext.requires.length > 0 && h("div", { className: "ce-ext-desc" }, t("layout.extRequires", { list: ext.requires.join(", ") })),
      ))),
    list !== null && h("div", { className: "ce-ext-actions" },
      list.extensions.length > 0 && h(Button, { variant: "contained", onClick: install, disabled: !!now || !wanted.length },
        now ? h(Spinner, { size: "sm" }) : h("i", { className: "bi bi-download" }),
        ` ${now ? t("company.chooseInstalling", { name: name(now) }) : t("layout.extInstall")}`),
      !list.extensions.length && h(Button, { variant: "contained", onClick: read }, t("access.tryAgain")),
      h(Button, { variant: "text", onClick: open, disabled: !!now }, t("company.skip"))),
    list !== null && h("p", { className: "ce-settings-hint" }, t("company.chooseLater")),
  );
}
