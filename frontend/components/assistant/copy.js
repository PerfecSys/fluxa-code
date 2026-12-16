// Copy a text: the clipboard API, else the old way (a hidden textarea and "copy"). The
// button says it worked for a moment.

import { h, useState, useI18n } from "/dist/fluxaway.js";
import { IconButton } from "/dist/fluxaway-components.js";

export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.style.cssText = "position: fixed; opacity: 0;";
    document.body.appendChild(area);
    area.select();
    document.execCommand("copy");
    area.remove();
  }
}

export function CopyButton({ text, className = "" }) {
  const { t } = useI18n();
  const [copied, setCopied] = useState(false);
  const copy = async (e) => {
    e.stopPropagation(); // in a row that opens something
    await copyText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1200);
  };
  return h(IconButton, { label: copied ? t("assistant.copied") : t("assistant.copy"), variant: "text", className, onClick: copy },
    h("i", { className: `bi bi-${copied ? "check2" : "copy"}` }));
}
