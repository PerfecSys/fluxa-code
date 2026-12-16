// Help → About Fluxa Code: the editor's name and the version installed (GET /api/config/version,
// without check: nothing goes to the network). Looking for a newer one stays in Settings → General.

import { h, useState, useEffect, useI18n } from "/dist/fluxaway.js";
import { Dialog, Button } from "/dist/fluxaway-components.js";

export function AboutDialog({ open, onClose }) {
  const { t } = useI18n();
  const [version, setVersion] = useState(null);

  useEffect(() => {
    if (!open) return;
    fetch("/api/config/version").then((r) => r.json()).then((v) => setVersion(v.version)).catch(() => {});
  }, [open]);

  return h(Dialog, { open, onClose, title: t("layout.aboutTitle") },
    h("div", { className: "ce-about" },
      h("i", { className: "bi bi-code-square ce-about-icon" }),
      h("div", null,
        h("div", { className: "ce-about-name" }, "Fluxa Code"),
        h("div", { className: "ce-about-version" }, t("layout.aboutVersion", { version: version ?? "…" })),
      ),
    ),
    h("div", { className: "ce-dialog-actions" },
      h(Button, { variant: "tonal", onClick: onClose }, t("layout.aboutClose")),
    ),
  );
}
