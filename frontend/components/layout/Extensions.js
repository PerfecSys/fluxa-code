// Settings → Extensions: the installed plugins (see plugins.js / backend/plugins.py) —
// switch them on and off, install one from a .zip, open the folder where they live — and the
// available ones, from the extension sources (AvailableExtensions.js). The editor comes with
// none: with nothing installed, it opens on the available ones.
// Switching takes effect on reload; an installed plugin, on restart (its backend).

import { h, useRef, useState, useI18n } from "/dist/fluxaway.js";
import { Button, Spinner, Switch } from "/dist/fluxaway-components.js";
import { Tabs } from "/dist/fluxaway-components-nav.js";
import { AvailableExtensions } from "./AvailableExtensions.js";
import { localized } from "./localized.js";

// canInstall false: the company's policy keeps the person from installing (app.js's limits) —
// what is installed still shows, with its switches.
export function Extensions({ plugins, onPlugins, toast, canInstall = true }) {
  const { t } = useI18n();
  const [tab, setTab] = useState(plugins.length || !canInstall ? "installed" : "available");
  if (!canInstall) {
    return h("div", { className: "ce-ext-closed" },
      h(Installed, { plugins, onPlugins, toast, canInstall }),
      h("p", { className: "ce-ext-note" }, t("layout.installBlocked")));
  }
  return h("div", { className: "ce-ext" },
    h(Tabs, { value: tab, onChange: setTab, className: "ce-ext-tabs", items: [
      { value: "installed", label: t("layout.extTabInstalled") },
      { value: "available", label: t("layout.extTabAvailable") },
    ] }),
    h("div", { role: "tabpanel", id: `panel-${tab}`, ariaLabelledby: `tab-${tab}` },
      tab === "installed" ? h(Installed, { plugins, onPlugins, toast }) : h(AvailableExtensions, { toast })),
  );
}

function Installed({ plugins, onPlugins, toast, canInstall = true }) {
  const { t, locale } = useI18n();
  const [busy, setBusy] = useState(null);
  const [changed, setChanged] = useState(false); // a switch moved: reload to apply
  const [installed, setInstalled] = useState(null); // id installed now: restart to load it
  const fileRef = useRef(null);

  const run = async (what, fn) => {
    setBusy(what);
    try { await fn(); } catch (err) { toast.error(err.message); } finally { setBusy(null); }
  };

  const toggle = (plugin) => run(plugin.id, async () => {
    const res = await fetch(`/api/plugins/${encodeURIComponent(plugin.id)}`, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: plugin.disabled }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail ?? t("layout.extToggleFailed"));
    // keep the errors of modules that failed in this page
    const failed = Object.fromEntries(plugins.filter((p) => p.error).map((p) => [p.id, p.error]));
    onPlugins(data.plugins.map((p) => ({ ...p, error: p.error ?? failed[p.id] ?? null })));
    setChanged(true);
  });

  const install = (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    run("install", async () => {
      const res = await fetch("/api/plugins/install", {
        method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail ?? t("layout.extInstallFailed"));
      setInstalled(data.id);
    });
  };

  const openFolder = () => run("folder", async () => {
    const res = await fetch("/api/plugins/open-folder", { method: "POST" });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail ?? t("layout.extFolderFailed"));
  });

  return h("div", { className: "ce-ext" },
    plugins.length === 0 && h("p", { className: "ce-ext-empty" }, t("layout.noExtensions")),
    h("ul", { className: "ce-ext-list" },
      plugins.map((p) => h("li", { key: p.id, className: `ce-ext-item${p.error ? " has-error" : ""}` },
        h("div", { className: "ce-ext-text" },
          h("div", { className: "ce-ext-name" },
            localized(p.name, locale),
            p.version && h("span", { className: "ce-ext-version" }, `v${p.version}`),
            h("span", { className: "ce-ext-badge" }, p.builtin ? t("layout.extBuiltin") : t("layout.extUserInstalled")),
          ),
          p.description && h("div", { className: "ce-ext-desc" }, localized(p.description, locale)),
          p.requires.length > 0 && h("div", { className: "ce-ext-desc" }, t("layout.extRequires", { list: p.requires.join(", ") })),
          p.error && h("div", { className: "ce-ext-error" }, p.error),
        ),
        // kept off by the company's policy (the vault's): no switch turns it on
        p.blocked ? h("span", { className: "ce-ext-muted" }, t("layout.extBlocked"))
          : busy === p.id ? h(Spinner, { size: "sm" }) : h(Switch, {
          label: p.disabled ? t("layout.extOff") : t("layout.extOn"),
          checked: !p.disabled,
          onChange: () => toggle(p),
        }),
      )),
    ),
    changed && h("div", { className: "ce-ext-note" },
      t("layout.reloadToApply"),
      h(Button, { variant: "tonal", onClick: () => location.reload() }, t("layout.reload"))),
    installed && h("div", { className: "ce-ext-note" },
      t("layout.extInstalled", { id: installed })),
    canInstall && h("div", { className: "ce-ext-actions" },
      h(Button, { variant: "tonal", onClick: () => fileRef.current?.click(), disabled: !!busy },
        busy === "install" ? h(Spinner, { size: "sm" }) : h("i", { className: "bi bi-file-earmark-zip" }), ` ${t("layout.installZip")}`),
      h(Button, { variant: "text", onClick: openFolder, disabled: !!busy },
        h("i", { className: "bi bi-folder2-open" }), ` ${t("layout.openExtensionsFolder")}`),
    ),
    h("input", { ref: fileRef, type: "file", accept: ".zip,application/zip", style: "display: none", onChange: install }),
  );
}
