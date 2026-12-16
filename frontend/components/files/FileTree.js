import { h, useMemo, useState, useEffect, useRef, useContextMenu, useI18n } from "/dist/fluxaway.js";
import { TreeView, EmptyState, IconButton, ContextMenu } from "/dist/fluxaway-components.js";
import { statusCode } from "../git/GitPanel.js";

const GIT_CLASS = { U: "u", A: "a", M: "m", D: "d", R: "r", C: "c", T: "m" };

// Decorate labels with git state: colored name + status letter for changed
// files, a dot for folders containing changes. A link to a folder (node.link "dir") shows as
// one, without what it holds: that is listed where it is (backend/routers/fs.py says why).
function withIcons(node, gitByPath, gitDirs) {
  const isDir = node.children !== undefined;
  const code = gitByPath[node.id];
  const dirDirty = isDir && gitDirs.has(node.id);
  const cls = code ? GIT_CLASS[code] ?? "m" : null;
  return {
    id: node.id,
    label: h("span", { className: cls ? `ce-git-mark-${cls}` : undefined },
      node.label,
      code && h("span", { className: "ce-git-tree-letter" }, code),
      dirDirty && !code && h("span", { className: "ce-git-tree-dot" }, "●"),
    ),
    icon: h("i", {
      className: isDir ? "bi bi-folder-fill" : node.link === "dir" ? "bi bi-folder-symlink" : "bi bi-file-earmark-code",
    }),
    children: isDir ? node.children.map((c) => withIcons(c, gitByPath, gitDirs)) : undefined,
  };
}

function flattenNodes(node, out) {
  out[node.id] = node;
  for (const child of node.children ?? []) flattenNodes(child, out);
  return out;
}

// Files their own program prints (a PDF reader, Word, Excel…) — "Print" in the menu.
const PRINTED_BY_ITS_PROGRAM = /\.(pdf|docx?|xlsx?|pptx?|odt|ods|odp|rtf)$/i;

export function FileTree({
  rootName, tree, selectedPath, expanded, onExpandedChange, onSelect, onRefresh,
  onCreateFile, onCreateFolder, onRename, onDelete, onMove, onPrint, onCopyPath, onReveal, onOpenExternal, onOpenLink,
  gitFiles,
}) {
  const { t } = useI18n();
  const { menu, openMenu, closeMenu } = useContextMenu();
  const [targetId, setTargetId] = useState(null);
  const bodyRef = useRef(null);
  const dragIdRef = useRef(null);

  const nodeById = useMemo(() => (tree ? flattenNodes(tree, {}) : {}), [tree]);

  const gitByPath = useMemo(() => {
    const map = {};
    for (const f of gitFiles ?? []) map[f.path] = statusCode(f.x, f.y);
    return map;
  }, [gitFiles]);

  const gitDirs = useMemo(() => {
    const set = new Set();
    for (const path of Object.keys(gitByPath)) {
      const parts = path.split("/").slice(0, -1);
      let acc = "";
      for (const part of parts) {
        acc = acc ? `${acc}/${part}` : part;
        set.add(acc);
      }
    }
    return set;
  }, [gitByPath]);

  // TreeView renders plain rows; flag them draggable after every render so
  // freshly expanded nodes get it too.
  useEffect(() => {
    if (!bodyRef.current) return;
    for (const el of bodyRef.current.querySelectorAll("[data-id]")) {
      el.draggable = el.dataset.id !== "";
    }
  });

  const handleContextMenu = (event) => {
    event.preventDefault();
    const row = event.target.closest?.("[data-id]");
    setTargetId(row ? row.dataset.id : "");
    openMenu(event);
  };

  // ── Drag & drop: move an entry into a folder (empty area = root) ──────────

  const clearDropHighlight = () => {
    bodyRef.current?.querySelectorAll(".ce-drop-target")
      .forEach((el) => el.classList.remove("ce-drop-target"));
  };

  // Folder that would receive the drop for this event, or null when invalid
  // (same parent as the source, the source itself, or inside its own subtree).
  const dropDirFor = (event) => {
    const src = dragIdRef.current;
    if (!src) return null;
    const row = event.target.closest?.("[data-id]");
    const overId = row ? row.dataset.id : "";
    const overNode = nodeById[overId];
    const destDir = overNode?.children !== undefined
      ? overId
      : overId.split("/").slice(0, -1).join("/");
    const srcParent = src.split("/").slice(0, -1).join("/");
    if (destDir === srcParent) return null;
    if (destDir === src || destDir.startsWith(`${src}/`)) return null;
    return destDir;
  };

  const handleDragStart = (event) => {
    const row = event.target.closest?.("[data-id]");
    if (!row || !row.dataset.id) { event.preventDefault(); return; }
    dragIdRef.current = row.dataset.id;
    event.dataTransfer.effectAllowed = "move";
    event.dataTransfer.setData("text/plain", row.dataset.id);
  };

  const handleDragOver = (event) => {
    const destDir = dropDirFor(event);
    if (destDir === null) { clearDropHighlight(); return; }
    event.preventDefault(); // required to allow the drop
    event.dataTransfer.dropEffect = "move";
    clearDropHighlight();
    const target = destDir === ""
      ? bodyRef.current
      : bodyRef.current?.querySelector(`[data-id="${CSS.escape(destDir)}"]`);
    target?.classList.add("ce-drop-target");
  };

  const handleDrop = (event) => {
    const destDir = dropDirFor(event);
    const src = dragIdRef.current;
    clearDropHighlight();
    dragIdRef.current = null;
    if (destDir === null || !src) return;
    event.preventDefault();
    onMove(src, destDir);
  };

  const handleDragEnd = () => {
    clearDropHighlight();
    dragIdRef.current = null;
  };

  if (!tree) {
    return h(EmptyState, {
      title: t("files.noFolderOpen"),
      description: t("files.noFolderOpenHint"),
    });
  }

  const items = tree.children.map((n) => withIcons(n, gitByPath, gitDirs));
  const target = nodeById[targetId ?? ""];
  const targetIsDir = target ? target.children !== undefined : true;
  const targetIsLink = !!target?.link;
  const targetIsRoot = (targetId ?? "") === "";

  // the menu's icons: Bootstrap's, as in the rest of the editor
  const icon = (name) => h("i", { className: `bi ${name}`, ariaHidden: "true" });
  const firstItems = target === undefined ? [] : [
    ...(targetIsDir ? [
      { label: t("files.newFile"), icon: icon("bi-file-earmark-plus"), onClick: () => onCreateFile(targetId) },
      { label: t("files.newFolder"), icon: icon("bi-folder-plus"), onClick: () => onCreateFolder(targetId) },
    ] : []),
    ...(!targetIsDir && onPrint && PRINTED_BY_ITS_PROGRAM.test(targetId) ? [
      { label: t("files.print"), icon: icon("bi-printer"), onClick: () => onPrint(targetId) },
    ] : []),
  ];
  // The divider only separates: a plain file's menu starts at Rename, with no line above it.
  const menuItems = target === undefined ? [] : [
    ...firstItems,
    ...(!targetIsRoot ? [
      ...(firstItems.length ? [{ divider: true }] : []),
      { label: t("files.rename"), icon: icon("bi-pencil"), onClick: () => onRename(targetId, targetIsDir) },
      { label: t("files.delete"), icon: icon("bi-trash3"), onClick: () => onDelete(targetId, targetIsDir, targetIsLink), danger: true },
      { divider: true },
      ...(onCopyPath ? [
        { label: t("files.copyPath"), icon: icon("bi-clipboard"), onClick: () => onCopyPath(targetId, false) },
        { label: t("files.copyRelativePath"), icon: icon("bi-clipboard"), onClick: () => onCopyPath(targetId, true) },
      ] : []),
      ...(onReveal ? [{ label: t("files.reveal"), icon: icon("bi-folder2-open"), onClick: () => onReveal(targetId) }] : []),
      ...(!targetIsDir && target?.link !== "dir" && onOpenExternal ? [{ label: t("files.openExternal"), icon: icon("bi-box-arrow-up-right"), onClick: () => onOpenExternal(targetId) }] : []),
    ] : []),
  ];

  return h("div", { className: "ce-filetree" },
    h("div", { className: "ce-filetree-header" },
      h("i", { className: "bi bi-folder2-open" }),
      h("span", { className: "ce-filetree-root" }, rootName),
      h(IconButton, {
        label: t("files.newFileAtRoot"),
        variant: "text",
        onClick: () => onCreateFile(""),
      }, h("i", { className: "bi bi-file-earmark-plus" })),
      h(IconButton, {
        label: t("files.newFolderAtRoot"),
        variant: "text",
        onClick: () => onCreateFolder(""),
      }, h("i", { className: "bi bi-folder-plus" })),
      h(IconButton, {
        label: t("files.refreshTree"),
        variant: "text",
        onClick: onRefresh,
      }, h("i", { className: "bi bi-arrow-clockwise" })),
    ),
    h("div", {
      ref: bodyRef,
      className: "ce-filetree-body",
      onContextMenu: handleContextMenu,
      onDragStart: handleDragStart,
      onDragOver: handleDragOver,
      onDrop: handleDrop,
      onDragEnd: handleDragEnd,
      onDragLeave: (e) => { if (e.target === bodyRef.current) clearDropHighlight(); },
    },
      items.length === 0
        ? h("p", { className: "ce-filetree-empty" }, t("files.emptyFolder"))
        : h(TreeView, {
            items,
            selected: selectedPath,
            onSelect: (id, node) => {
              if (nodeById[id]?.link === "dir") onOpenLink?.(nodeById[id]);
              else if (node.children === undefined) onSelect(id);
              // Clicking a folder row toggles it (like VS Code) — the caret
              // alone is a small target.
              else if (onExpandedChange) {
                const open = (expanded ?? []).includes(id);
                onExpandedChange(open ? expanded.filter((x) => x !== id) : [...(expanded ?? []), id]);
              }
            },
            // Controlled expansion: survives tree reloads (create/rename/delete)
            // and is persisted per workspace by the app.
            expanded,
            onExpandedChange,
          }),
      h(ContextMenu, {
        open: menu.open,
        x: menu.x,
        y: menu.y,
        onClose: closeMenu,
        ariaLabel: t("files.actions"),
        items: menuItems,
      }),
    ),
  );
}
