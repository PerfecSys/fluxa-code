// "Clone repository…": the address, the folder to put it in and the new folder's name
// (from the address, until the user types one). POST /api/git/clone makes it; the app then
// opens the folder as the workspace.

import { h, useState, useEffect, useRef, useI18n } from "/dist/fluxaway.js";
import { Dialog, Button, TextField, Spinner } from "/dist/fluxaway-components.js";

// git's own choice of folder: the last segment of the URL without ".git"
export function repoName(url) {
  const tail = url.trim().replace(/[/\\]+$/, "").split(/[/\\:]/).pop() ?? "";
  return tail.endsWith(".git") ? tail.slice(0, -4) : tail;
}

const parentOf = (path) => {
  const p = (path ?? "").replace(/\\/g, "/").replace(/\/+$/, "");
  const i = p.lastIndexOf("/");
  return i > 0 ? p.slice(0, i) : p;
};

export function CloneDialog({ open, workspaceRoot, onClose, onCloned }) {
  const { t } = useI18n();
  const [url, setUrl] = useState("");
  const [parent, setParent] = useState("");
  const [name, setName] = useState("");
  const [typedName, setTypedName] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const urlRef = useRef(null);

  useEffect(() => {
    if (!open) return;
    setUrl(""); setName(""); setTypedName(false); setBusy(false); setError(null);
    // beside the open folder, else the home folder (what /browse lists with no path)
    if (workspaceRoot) setParent(parentOf(workspaceRoot));
    else fetch("/api/fs/browse?path=").then((r) => r.json()).then((d) => setParent((cur) => cur || d.path)).catch(() => {});
    const id = setTimeout(() => urlRef.current?.focus(), 60);
    return () => clearTimeout(id);
  }, [open]);

  const folder = (typedName ? name : repoName(url)).trim();
  const target = parent && folder ? `${parent.replace(/\/+$/, "")}/${folder}` : "";

  const clone = async () => {
    if (!url.trim() || !parent.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/git/clone", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: url.trim(), parent: parent.trim(), name: folder || null }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail ?? t("git.commandFailed", { command: "clone" }));
      onCloned(data.path);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };
  const onKeyDown = (e) => { if (e.key === "Enter") { e.preventDefault(); clone(); } };

  return h(Dialog, { open, onClose: busy ? () => {} : onClose, title: t("git.cloneTitle") },
    h("div", { className: "ce-clone" },
      h(TextField, {
        ref: urlRef, label: t("git.cloneUrl"), value: url, placeholder: t("git.cloneUrlPlaceholder"),
        spellcheck: "false", disabled: busy, onInput: (e) => setUrl(e.target.value), onKeyDown,
      }),
      h(TextField, {
        label: t("git.cloneParent"), value: parent, spellcheck: "false", disabled: busy,
        onInput: (e) => setParent(e.target.value.replace(/\\/g, "/")), onKeyDown,
      }),
      h(TextField, {
        label: t("git.cloneName"), value: typedName ? name : repoName(url), spellcheck: "false", disabled: busy,
        onInput: (e) => { setTypedName(true); setName(e.target.value); }, onKeyDown,
      }),
      target && h("p", { className: "ce-clone-hint" }, t("git.cloneHint", { path: target })),
      error && h("div", { className: "ce-picker-error" }, error),
      h("div", { className: "ce-dialog-actions" },
        busy && h("span", { className: "ce-clone-busy" }, h(Spinner, { size: "sm" }), ` ${t("git.cloning")}`),
        h(Button, { variant: "text", disabled: busy, onClick: onClose }, t("layout.cancel")),
        h(Button, { variant: "contained", disabled: busy || !url.trim() || !parent.trim(), onClick: clone }, t("git.cloneButton")),
      ),
    ),
  );
}
