// The editor linked to the company with one click (backend/company.py): the screens that ask the
// person before anything happens. LinkGate: the editor was opened by a link, which any site can
// make — the vault's address in it, to check. ServersGate: the servers that vault names for this
// person. Both are the whole window (as the vault's gate is), and end by opening it again.

import { h, useState, useI18n } from "/dist/fluxaway.js";
import { Alert, Button, Spinner } from "/dist/fluxaway-components.js";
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
