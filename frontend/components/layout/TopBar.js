import { h, useState, useEffect, useRef, useI18n } from "/dist/fluxaway.js";
import { IconButton } from "/dist/fluxaway-components.js";
import { MenuBar } from "./MenuBar.js";

// What an assistant's panel shows while it stands still for the person: a permission or a question,
// a proposed change, a plan to approve (components/assistant: panel.css, assistant.css).
const ASKING = ".ce-agent-tool.is-waiting, .ce-proposal-actions, .ce-agent-planbar";

// Opens and closes the assistants' column. Closed, it still runs — and a question in there would
// wait with nothing on screen to say so: the button gets a mark, and onAsks a message when it comes.
function AssistantToggle({ open, name, onToggle, onAsks }) {
  const { t } = useI18n();
  const [asking, setAsking] = useState(false);
  const message = t("layout.assistantAsks", { name });
  const tellRef = useRef(null);
  tellRef.current = () => onAsks(message);
  useEffect(() => {
    const panel = document.getElementById("ce-assistant-panel");
    if (open || !panel) { setAsking(false); return; }
    let now = !!panel.querySelector(ASKING); // closed over a question: seen already, just the mark
    setAsking(now);
    const observer = new MutationObserver(() => {
      const next = !!panel.querySelector(ASKING);
      if (next === now) return;
      now = next;
      setAsking(next);
      if (next) tellRef.current();
    });
    observer.observe(panel, { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
    return () => observer.disconnect();
  }, [open]);
  const label = open ? t("layout.closeAssistant") : t("layout.openAssistant");
  return h(IconButton, {
    label: asking ? `${label}: ${message}` : label,
    className: asking ? "ce-topbar-asking" : "",
    ariaExpanded: String(open), ariaControls: "ce-assistant-panel",
    variant: open ? "tonal" : "text", onClick: onToggle,
  }, h("i", { className: "bi bi-chat-dots" }));
}

export function TopBar({
  workspaceRoot, terminalOpen, onToggleTerminal, assistantOpen, assistantName, onToggleAssistant, onAssistantAsks,
  onOpenSettings, menuActions,
}) {
  const { t } = useI18n();
  return h("header", { className: "ce-topbar" },
    h("div", { className: "ce-topbar-brand" },
      h("i", { className: "bi bi-code-square" }),
      h("span", null, "Fluxa Code"),
    ),
    h(MenuBar, menuActions),
    h("div", { className: "ce-topbar-status" },
      h("span", { className: "ce-topbar-workspace" },
        workspaceRoot || t("layout.noFolderOpen"),
      ),
    ),
    // no handler: the company's policy closes the terminal in this editor (app.js's limits)
    onToggleTerminal && h(IconButton, {
      label: terminalOpen ? t("layout.closeTerminal") : t("layout.openTerminal"),
      variant: terminalOpen ? "tonal" : "text",
      onClick: onToggleTerminal,
    }, h("i", { className: "bi bi-terminal" })),
    h(AssistantToggle, { open: assistantOpen, name: assistantName, onToggle: onToggleAssistant, onAsks: onAssistantAsks }),
    h(IconButton, {
      label: t("layout.settings"),
      variant: "text",
      onClick: onOpenSettings,
    }, h("i", { className: "bi bi-gear" })),
  );
}
