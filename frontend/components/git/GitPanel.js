import { h, useState, useEffect, useCallback, useRef, useI18n } from "/dist/fluxaway.js";
import { Button, EmptyState, IconButton } from "/dist/fluxaway-components.js";
import { useConfirm, usePrompt } from "../common/dialogs.js";
import { FitMenu, menuLabel, menuIcon as icon } from "../common/FitMenu.js";
import { usePersistedState } from "../common/usePersistedState.js";
import { i18n } from "../../i18n.js";

// Porcelain pairs of an unmerged path (git status --porcelain, "unmerged" table).
const CONFLICT_CODES = new Set(["DD", "AU", "UD", "UA", "DU", "AA", "UU"]);
const isConflict = (f) => CONFLICT_CODES.has(f.x + f.y);

// One-letter badge for a porcelain status pair.
export function statusCode(x, y) {
  if (CONFLICT_CODES.has(x + y)) return "C"; // conflict
  if (x === "?" || y === "?") return "U"; // untracked
  const c = x !== " " ? x : y;
  return c === " " ? "" : c;
}

const CODE_CLASS = { U: "u", A: "a", M: "m", D: "d", R: "r", T: "m", C: "c" };

const PAGE = 50;
// Ref chips a commit row shows before folding the rest into "+N".
const MAX_REFS = 2;

// Headers of a unified diff that the rows don't show.
const DIFF_NOISE = ["diff --git", "index ", "--- ", "+++ ", "new file", "deleted file", "old mode", "new mode",
  "similarity index", "dissimilarity index", "rename from", "rename to", "copy from", "copy to", "Binary files",
  "\\ No newline"];

// Renders `git diff` output with the same look as the chat proposal diff.
function UnifiedDiff({ text }) {
  const { t } = useI18n();
  const rows = [];
  for (const line of (text ?? "").split("\n")) {
    if (!line || DIFF_NOISE.some((p) => line.startsWith(p))) continue;
    if (line.startsWith("@@")) {
      rows.push(h("div", { key: rows.length, className: "ce-diff-skip" }, line.split("@@")[1]?.trim() || "…"));
      continue;
    }
    const type = line[0] === "+" ? "add" : line[0] === "-" ? "del" : "ctx";
    rows.push(h("div", { key: rows.length, className: `ce-diff-line ce-diff-${type}` },
      h("span", { className: "ce-diff-sign" }, line[0] === " " ? " " : line[0] || " "),
      h("span", { className: "ce-diff-text" }, line.slice(1)),
    ));
  }
  if (rows.length === 0) rows.push(h("div", { key: 0, className: "ce-diff-skip" }, t("git.noDiff")));
  return h("div", { className: "ce-diff ce-git-diff" }, rows);
}

function FileRow({ file, staged, openDiff, onToggleDiff, onStage, onUnstage, onDiscard, onOpen }) {
  const { t } = useI18n();
  const code = staged ? file.x : statusCode(file.x, file.y);
  const conflict = !staged && isConflict(file);
  const isOpen = openDiff?.path === file.path && openDiff?.staged === staged;
  return h("div", { className: `ce-git-item${conflict ? " ce-git-item-conflict" : ""}` },
    h("div", { className: "ce-git-row" },
      h("button", {
        type: "button",
        className: "ce-git-file",
        title: conflict ? t("git.resolveTitle", { path: file.path }) : t("git.fileTitle", { path: file.path }),
        onClick: () => (conflict ? onOpen(file.path) : onToggleDiff(file.path, staged)),
      },
        h("span", { className: `ce-git-badge ce-git-badge-${CODE_CLASS[code] ?? "m"}` }, code),
        h("span", { className: "ce-git-name" }, file.path.split("/").pop()),
        h("span", { className: "ce-git-dir" }, file.path.split("/").slice(0, -1).join("/")),
      ),
      h("div", { className: "ce-git-actions" },
        h(IconButton, { label: conflict ? t("git.resolve") : t("git.openFile"), variant: "text", onClick: () => onOpen(file.path) },
          h("i", { className: conflict ? "bi bi-tools" : "bi bi-box-arrow-up-right" })),
        !staged && !conflict && h(IconButton, {
          label: file.x === "?" ? t("git.discardNew") : t("git.discard"), variant: "text", onClick: () => onDiscard(file),
        }, h("i", { className: file.x === "?" ? "bi bi-trash3" : "bi bi-arrow-counterclockwise" })),
        staged
          ? h(IconButton, { label: t("git.unstage"), variant: "text", onClick: () => onUnstage(file.path) },
              h("i", { className: "bi bi-dash-lg" }))
          : h(IconButton, { label: t("git.stage"), variant: "text", onClick: () => onStage(file.path) },
              h("i", { className: "bi bi-plus-lg" })),
      ),
    ),
    isOpen && (openDiff.data
      ? (openDiff.data.isNew
          ? h("div", { className: "ce-diff ce-git-diff" },
              (openDiff.data.content ?? "").split("\n").map((l, i) =>
                h("div", { key: i, className: "ce-diff-line ce-diff-add" },
                  h("span", { className: "ce-diff-sign" }, "+"),
                  h("span", { className: "ce-diff-text" }, l))))
          : h(UnifiedDiff, { text: openDiff.data.diff }))
      : h("div", { className: "ce-git-loading" }, t("git.loadingDiff"))),
  );
}

// "HEAD -> main, origin/main, tag: v1" → chips. The HEAD arrow marks the branch it points at.
function parseRefs(refs) {
  return (refs ?? "").split(",").map((s) => s.trim()).filter(Boolean).map((ref) => {
    if (ref.startsWith("HEAD -> ")) return { name: ref.slice(8), kind: "head" };
    if (ref === "HEAD") return { name: "HEAD", kind: "head" };
    if (ref.startsWith("tag: ")) return { name: ref.slice(5), kind: "tag" };
    return { name: ref, kind: ref.includes("/") ? "remote" : "branch" };
  });
}

// "há 3 horas" up to a month, then a short date.
function formatWhen(iso, locale) {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso ?? "";
  try {
    const seconds = (date.getTime() - Date.now()) / 1000;
    const abs = Math.abs(seconds);
    if (abs > 30 * 86400) {
      const sameYear = date.getFullYear() === new Date().getFullYear();
      return new Intl.DateTimeFormat(locale, { day: "2-digit", month: "short", year: sameYear ? undefined : "numeric" }).format(date);
    }
    const rtf = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
    if (abs < 60) return rtf.format(Math.round(seconds), "second");
    if (abs < 3600) return rtf.format(Math.round(seconds / 60), "minute");
    if (abs < 86400) return rtf.format(Math.round(seconds / 3600), "hour");
    return rtf.format(Math.round(seconds / 86400), "day");
  } catch {
    return iso.slice(0, 10);
  }
}

// One commit of the history; open: { data, file } when expanded.
function CommitRow({ commit, open, locale, onToggle, onToggleFile }) {
  const { t } = useI18n();
  const refs = parseRefs(commit.refs);
  const shown = refs.slice(0, MAX_REFS);
  const hidden = refs.slice(MAX_REFS);
  return h("div", { className: "ce-git-item" },
    h("button", {
      type: "button",
      className: `ce-git-commit-row${open ? " is-open" : ""}`,
      "data-commit": commit.hash,
      title: t("git.commitTitle", { short: commit.short }),
      onClick: () => onToggle(commit.hash),
    },
      h("div", { className: "ce-git-commit-line" },
        h("span", { className: "ce-git-hash" }, commit.short),
        h("span", { className: "ce-git-subject" }, commit.subject),
        shown.map((r) => h("span", { key: r.name, className: `ce-git-ref ce-git-ref-${r.kind}`, title: r.name }, r.name)),
        hidden.length > 0 && h("span", { className: "ce-git-ref", title: hidden.map((r) => r.name).join(", ") }, `+${hidden.length}`),
      ),
      h("div", { className: "ce-git-commit-meta" }, `${commit.author} · ${formatWhen(commit.date, locale)}`),
    ),
    open && (open.data
      ? h("div", { className: "ce-git-commit-detail" },
          h("div", { className: "ce-git-commit-subject" }, open.data.subject),
          open.data.body && h("pre", { className: "ce-git-commit-body" }, open.data.body),
          open.data.files.length === 0 && h("p", { className: "ce-git-clean" }, t("git.noFiles")),
          open.data.files.map((f) => h("div", { key: f.path, className: "ce-git-item" },
            h("button", {
              type: "button",
              className: "ce-git-file",
              title: t("git.fileTitle", { path: f.path }),
              onClick: () => onToggleFile(f.path),
            },
              h("span", { className: `ce-git-badge ce-git-badge-${CODE_CLASS[f.status] ?? "m"}` }, f.status),
              h("span", { className: "ce-git-name" }, f.path.split("/").pop()),
              h("span", { className: "ce-git-dir" }, f.path.split("/").slice(0, -1).join("/")),
              h("span", { className: "ce-git-counts" },
                f.additions != null && h("span", { className: "ce-git-add" }, `+${f.additions}`),
                f.additions != null && f.deletions != null && " ",
                f.deletions != null && h("span", { className: "ce-git-del" }, `−${f.deletions}`)),
            ),
            open.file?.path === f.path && (open.file.diff != null
              ? h(UnifiedDiff, { text: open.file.diff })
              : h("div", { className: "ce-git-loading" }, t("git.loadingDiff"))),
          )),
        )
      : h("div", { className: "ce-git-loading" }, t("git.loadingCommit"))),
  );
}

async function getJson(url, command) {
  const res = await fetch(url);
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail ?? i18n.t("git.commandFailed", { command }));
  return data;
}

export function GitPanel({ active, refreshTick, workspaceRoot, onStatusChange, onOpenFile, onFilesChanged, onClone, focusCommit, toast }) {
  const { t } = useI18n();
  const [state, setState] = useState(null); // { isRepo, branch, files, conflicts, stashes… }
  const [error, setError] = useState(null);
  const [openDiff, setOpenDiff] = useState(null); // { path, staged, data }
  const [message, setMessage] = useState("");
  const [amend, setAmend] = useState(false);
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState(null); // { commits, hasMore }
  const [historyOpen, setHistoryOpen] = usePersistedState("ce-git-history-open", true);
  const [openCommit, setOpenCommit] = useState(null); // { hash, data, file: { path, diff } }
  const [branchMenu, setBranchMenu] = useState(null); // { at: { x, y }, data, mode: "checkout" | "merge" }
  const [moreMenu, setMoreMenu] = useState(null); // { x, y }
  // A click on the button that opened a menu closes it (the menu's own mousedown
  // handler runs first) — the click that follows must not reopen it.
  const menuWasOpen = useRef(false);
  const { confirm, dialog: confirmDialog } = useConfirm();
  const { prompt, dialog: promptDialog } = usePrompt();

  // The callbacks translate with i18n.t (the store's current language), not the
  // render's t, so it isn't among their dependencies.
  const loadHistory = useCallback(async (skip = 0) => {
    const params = new URLSearchParams({ skip, limit: PAGE });
    const data = await getJson(`/api/git/log?${params}`, "log");
    setHistory((cur) => (skip === 0 || !cur
      ? data
      : { commits: [...cur.commits, ...data.commits], hasMore: data.hasMore }));
  }, []);

  const refresh = useCallback(async () => {
    if (!workspaceRoot) { setState(null); setHistory(null); onStatusChange?.(null); return; }
    try {
      const data = await getJson("/api/git/status", "status");
      setState(data);
      setError(null);
      onStatusChange?.(data);
      if (data.isRepo) {
        try { await loadHistory(0); } catch (err) { setError(err.message); }
      } else {
        setHistory(null);
      }
    } catch (err) {
      setState(null);
      setError(err.message);
      onStatusChange?.(null);
    }
  }, [workspaceRoot, onStatusChange, loadHistory]);

  useEffect(() => { refresh(); }, [refresh, refreshTick]);
  useEffect(() => { if (active) refresh(); }, [active]);

  const act = useCallback(async (endpoint, body) => {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch(`/api/git/${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail ?? i18n.t("git.commandFailed", { command: endpoint }));
      setOpenDiff(null);
      await refresh();
      return data;
    } catch (err) {
      setError(err.message);
      return null;
    } finally {
      setBusy(false);
    }
  }, [refresh]);

  const toggleDiff = useCallback(async (path, staged) => {
    setOpenDiff((cur) => (cur?.path === path && cur?.staged === staged ? null : { path, staged, data: null }));
    const params = new URLSearchParams({ path, staged });
    try {
      const data = await getJson(`/api/git/diff?${params}`, "diff");
      setOpenDiff((cur) => (cur?.path === path && cur?.staged === staged ? { ...cur, data } : cur));
    } catch (err) {
      setError(err.message);
    }
  }, []);

  const discard = useCallback(async ({ path, x }) => {
    // a file git doesn't have (untracked) isn't restored: it is deleted, and the question says so
    if (!(await confirm(i18n.t(x === "?" ? "git.discardNewConfirm" : "git.discardConfirm", { path })))) return;
    // Discard touches files on disk (restores or deletes), so the tree and
    // any open tab need to reload too.
    if (await act("discard", { paths: [path] })) onFilesChanged?.(path);
  }, [confirm, act, onFilesChanged]);

  // Checkout, branch, stash and pull all rewrite the working tree.
  const actOnTree = useCallback(async (endpoint, body) => {
    const data = await act(endpoint, body);
    if (data) onFilesChanged?.();
    return data;
  }, [act, onFilesChanged]);

  // After a merge or a pull that merges: what happened, and the first conflicted file
  // opens in the editor (its bar and buttons take it from there).
  const afterMerge = useCallback((data) => {
    if (!data) return;
    if (data.conflicts) {
      const paths = data.paths ?? [];
      toast?.warning?.(i18n.t("git.mergeHadConflicts", { count: paths.length }))
        ?? setError(i18n.t("git.mergeHadConflicts", { count: paths.length }));
      if (paths[0]) onOpenFile?.(paths[0]);
    } else {
      toast?.success?.(i18n.t("git.merged"));
    }
  }, [toast, onOpenFile]);

  const pull = useCallback(async (merge = false) => {
    setBusy(true);
    setError(null);
    try {
      const res = await fetch("/api/git/pull", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ merge }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 409 && !merge) {
        // diverged: a fast-forward can't do it — a merge can
        setBusy(false);
        if (await confirm(i18n.t("git.pullDiverged"))) await pull(true);
        return;
      }
      if (!res.ok) throw new Error(data.detail ?? i18n.t("git.commandFailed", { command: "pull" }));
      setOpenDiff(null);
      await refresh();
      onFilesChanged?.();
      if (merge) afterMerge(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }, [confirm, refresh, onFilesChanged, afterMerge]);

  const mergeBranch = useCallback(async (branch) => {
    if (!(await confirm(i18n.t("git.mergeConfirm", { branch, current: state?.branch ?? "HEAD" })))) return;
    afterMerge(await actOnTree("merge", { branch }));
  }, [confirm, state?.branch, actOnTree, afterMerge]);

  const abortOperation = useCallback(async () => {
    if (!state?.operation) return;
    if (!(await confirm(i18n.t("git.abortConfirm", { operation: state.operation })))) return;
    await actOnTree("operation-abort", {});
  }, [confirm, state?.operation, actOnTree]);

  const continueOperation = useCallback(async () => {
    if (await act("operation-continue", {})) toast?.success?.(i18n.t("git.merged"));
  }, [act, toast]);

  const toggleCommit = useCallback(async (hash) => {
    if (openCommit?.hash === hash) { setOpenCommit(null); return; }
    setOpenCommit({ hash, data: null, file: null });
    try {
      const data = await getJson(`/api/git/show?${new URLSearchParams({ hash })}`, "show");
      setOpenCommit((cur) => (cur?.hash === hash ? { ...cur, data } : cur));
    } catch (err) {
      setError(err.message);
    }
  }, [openCommit?.hash]);

  const toggleCommitFile = useCallback(async (path) => {
    if (!openCommit) return;
    const { hash } = openCommit;
    if (openCommit.file?.path === path) { setOpenCommit((cur) => (cur ? { ...cur, file: null } : cur)); return; }
    setOpenCommit((cur) => (cur ? { ...cur, file: { path, diff: null } } : cur));
    try {
      const data = await getJson(`/api/git/show-diff?${new URLSearchParams({ hash, path })}`, "show");
      setOpenCommit((cur) => (cur?.hash === hash && cur.file?.path === path ? { ...cur, file: { path, diff: data.diff } } : cur));
    } catch (err) {
      setError(err.message);
    }
  }, [openCommit]);

  // A click on the blame column (blame.js): the history opens on that commit.
  useEffect(() => {
    if (!focusCommit?.hash) return;
    setHistoryOpen(true);
    toggleCommit(focusCommit.hash);
    setTimeout(() => document.querySelector(`[data-commit="${focusCommit.hash}"]`)?.scrollIntoView({ block: "center" }), 100);
  }, [focusCommit?.tick]);

  const closeMenus = useCallback(() => {
    setBranchMenu(null);
    setMoreMenu(null);
  }, []);
  const anyMenuOpen = !!(branchMenu || moreMenu);
  const rememberMenu = () => { menuWasOpen.current = anyMenuOpen; };

  const openBranchMenu = async (e, mode = "checkout") => {
    if (menuWasOpen.current) return;
    const box = e.currentTarget.getBoundingClientRect();
    setBranchMenu({ at: { x: box.left, y: box.bottom + 2 }, data: null, mode });
    try {
      const data = await getJson("/api/git/branches", "branch");
      setBranchMenu((cur) => (cur ? { ...cur, data } : cur));
    } catch (err) {
      setError(err.message);
      setBranchMenu(null);
    }
  };

  const openMoreMenu = (e) => {
    if (menuWasOpen.current) return;
    const box = e.currentTarget.getBoundingClientRect();
    setMoreMenu({ x: box.right, y: box.bottom + 2 });
  };
  // "Merge a branch…" in the ⋯ menu: the branch menu again, choosing what to merge.
  const moreAt = useRef(null);
  const openMergeMenu = async () => {
    const at = moreAt.current ?? { x: 40, y: 40 };
    setBranchMenu({ at, data: null, mode: "merge" });
    try {
      const data = await getJson("/api/git/branches", "branch");
      setBranchMenu((cur) => (cur ? { ...cur, data } : cur));
    } catch (err) {
      setError(err.message);
      setBranchMenu(null);
    }
  };

  const newBranch = async () => {
    const name = await prompt(i18n.t("git.newBranchPrompt"));
    if (name) await actOnTree("branch", { name, checkout: true });
  };

  const files = state?.files ?? [];
  const staged = files.filter((f) => !isConflict(f) && f.x !== " " && f.x !== "?");
  const unstaged = files.filter((f) => isConflict(f) || f.y !== " " || f.x === "?");
  const lastCommit = history?.commits[0] ?? null;
  const stashes = state?.stashes ?? 0;

  const toggleAmend = () => {
    const next = !amend;
    if (next && !message.trim() && lastCommit) setMessage(lastCommit.subject);
    setAmend(next);
  };

  const commit = async () => {
    if (await act("commit", { message, amend })) {
      setMessage("");
      setAmend(false);
      setOpenCommit(null); // an amend replaced the hash it may have shown
    }
  };

  const track = (b) => [b.ahead > 0 && `↑${b.ahead}`, b.behind > 0 && `↓${b.behind}`].filter(Boolean).join(" ") || undefined;
  const merging = branchMenu?.mode === "merge";
  const pick = (name) => (merging ? mergeBranch(name) : actOnTree("checkout", { branch: name }));
  const branchItems = !branchMenu ? [] : !branchMenu.data
    ? [{ key: "loading", label: t("git.loadingBranches"), disabled: true }]
    : [
      ...(merging ? [{ key: "merge-title", label: t("git.mergeInto", { branch: state?.branch ?? "HEAD" }), disabled: true }] : []),
      ...branchMenu.data.local.map((b) => ({
        key: `l:${b.name}`, label: menuLabel(b.name, track(b)), disabled: b.current,
        icon: h("i", { className: `bi ${b.current ? "bi-check2" : merging ? "bi-sign-merge-left" : "bi-signpost-split"}` }),
        onClick: () => pick(b.name),
      })),
      ...(branchMenu.data.remote.length ? [
        { key: "d-remote", divider: true },
        { key: "remotes", label: t("git.remotes"), disabled: true },
        ...branchMenu.data.remote.map((name) => ({
          key: `r:${name}`, label: name, icon: icon("cloud"),
          onClick: () => pick(name),
        })),
      ] : []),
      ...(merging ? [] : [
        { key: "d-new", divider: true },
        { key: "new", label: t("git.newBranch"), icon: icon("plus-lg"), onClick: newBranch },
      ]),
    ];

  const moreItems = !state?.isRepo ? [] : [
    ...(state.hasRemote ? [
      { key: "fetch", label: t("git.fetch"), icon: icon("cloud-arrow-down"), onClick: () => act("fetch", {}) },
      { key: "pull-merge", label: t("git.pullMerge"), icon: icon("arrow-down-up"), disabled: !!state.operation, onClick: () => pull(true) },
    ] : []),
    { key: "merge", label: t("git.mergeBranch"), icon: icon("sign-merge-left"), disabled: !!state.operation || state.detached,
      onClick: () => queueMicrotask(openMergeMenu) },
    ...(onClone ? [{ key: "clone", label: t("git.clone"), icon: icon("cloud-download"), onClick: onClone }] : []),
    { key: "d-stash", divider: true },
    { key: "stash", label: t("git.stash"), icon: icon("box-arrow-in-down"), disabled: files.length === 0,
      onClick: () => actOnTree("stash", {}) },
    { key: "pop", label: t("git.stashPop", { count: stashes }), icon: icon("box-arrow-up"), disabled: stashes === 0,
      onClick: () => actOnTree("stash-pop", {}) },
    { key: "d-amend", divider: true },
    { key: "amend", label: t("git.amendToggle"), icon: icon(amend ? "check2-square" : "square"), disabled: !lastCommit,
      onClick: toggleAmend },
  ];

  const conflictCount = state?.conflictPaths?.length ?? 0;
  const operationBanner = state?.operation && h("div", { className: `ce-git-operation${conflictCount ? " has-conflicts" : ""}`, role: "alert" },
    h("div", { className: "ce-git-operation-line" },
      h("i", { className: conflictCount ? "bi bi-exclamation-triangle" : "bi bi-check2-circle" }),
      h("span", { className: "ce-git-operation-title" }, t(`git.operation.${state.operation}`, { head: state.operationHead ?? "?" }))),
    h("div", { className: "ce-git-operation-hint" },
      conflictCount ? t("git.operationConflicts", { count: conflictCount }) : t("git.operationResolved")),
    h("div", { className: "ce-git-operation-actions" },
      h(Button, { variant: "text", disabled: busy, onClick: abortOperation }, t("git.abort")),
      h(Button, { variant: conflictCount ? "text" : "contained", disabled: busy || conflictCount > 0, onClick: continueOperation }, t("git.continue")),
    ));

  let body;
  if (!workspaceRoot) {
    body = h("div", { className: "ce-git-norepo" },
      h(EmptyState, { title: t("git.noFolder"), description: t("git.noFolderHint") }),
      onClone && h(Button, { variant: "tonal", onClick: onClone }, h("i", { className: "bi bi-cloud-download" }), ` ${t("git.clone")}`),
    );
  } else if (state && !state.isRepo) {
    body = h("div", { className: "ce-git-norepo" },
      h(EmptyState, { title: t("git.notRepo"), description: t("git.notRepoHint") }),
      h(Button, { variant: "tonal", disabled: busy, onClick: () => act("init", {}) }, "git init"),
      onClone && h(Button, { variant: "text", onClick: onClone }, h("i", { className: "bi bi-cloud-download" }), ` ${t("git.clone")}`),
    );
  } else {
    body = h("div", { className: "ce-git-lists" },
      operationBanner,
      !state?.operation && state?.conflicts && h("div", { className: "ce-git-conflicts", role: "alert" },
        h("i", { className: "bi bi-exclamation-triangle" }),
        h("span", null, t("git.conflicts"))),
      staged.length > 0 && h("div", { className: "ce-git-group" },
        h("div", { className: "ce-git-group-title" }, t("git.stagedChanges", { count: staged.length })),
        staged.map((f) => h(FileRow, {
          key: `s:${f.path}`, file: f, staged: true, openDiff,
          onToggleDiff: toggleDiff, onUnstage: (p) => act("unstage", { paths: [p] }),
          onStage: () => {}, onDiscard: discard, onOpen: onOpenFile,
        })),
      ),
      h("div", { className: "ce-git-group" },
        h("div", { className: "ce-git-group-title" }, t("git.changes", { count: unstaged.length })),
        unstaged.length === 0
          ? h("p", { className: "ce-git-clean" }, staged.length ? t("git.allStaged") : t("git.clean"))
          : unstaged.map((f) => h(FileRow, {
              key: `u:${f.path}`, file: f, staged: false, openDiff,
              onToggleDiff: toggleDiff, onStage: (p) => act("stage", { paths: [p] }),
              onUnstage: () => {}, onDiscard: discard, onOpen: onOpenFile,
            })),
      ),
      unstaged.length > 0 && h("div", { className: "ce-git-stage-all" },
        h(Button, { variant: "text", disabled: busy, onClick: () => act("stage", { paths: unstaged.map((f) => f.path) }) },
          t("git.stageAll")),
      ),
      state?.isRepo && h("div", { className: "ce-git-group ce-git-history" },
        h("button", {
          type: "button",
          className: "ce-git-section-toggle",
          ariaExpanded: historyOpen ? "true" : "false",
          onClick: () => setHistoryOpen(!historyOpen),
        },
          h("i", { className: `bi bi-chevron-${historyOpen ? "down" : "right"}` }),
          t("git.history")),
        historyOpen && (history === null
          ? h("div", { className: "ce-git-loading" }, t("git.loadingHistory"))
          : history.commits.length === 0
            ? h("p", { className: "ce-git-clean" }, t("git.noCommits"))
            : [
              ...history.commits.map((c) => h(CommitRow, {
                key: c.hash, commit: c, locale: i18n.locale,
                open: openCommit?.hash === c.hash ? openCommit : null,
                onToggle: toggleCommit, onToggleFile: toggleCommitFile,
              })),
              history.hasMore && h("div", { key: "more", className: "ce-git-stage-all" },
                h(Button, {
                  variant: "text", disabled: busy,
                  onClick: () => loadHistory(history.commits.length).catch((err) => setError(err.message)),
                }, t("git.showMore"))),
            ]),
      ),
    );
  }

  const branchLabel = state?.detached ? t("git.detached") : state?.branch;

  return h("div", { className: "ce-git" },
    h("div", { className: "ce-git-header" },
      h("i", { className: "bi bi-git" }),
      h("span", { className: "ce-git-title" }, "Git"),
      state?.isRepo && h("button", {
        type: "button",
        className: "ce-git-branch",
        title: t("git.branches"),
        disabled: busy,
        onMouseDown: rememberMenu,
        onClick: openBranchMenu,
      },
        h("i", { className: "bi bi-signpost-split" }),
        h("span", { className: "ce-git-branch-name" }, branchLabel ?? "…"),
        h("i", { className: "bi bi-chevron-down ce-git-caret" })),
      h("div", { className: "ce-git-tools" },
        state?.isRepo && state.hasRemote && h(IconButton, {
          label: state.behind > 0 ? t("git.pullBehind", { count: state.behind }) : t("git.pull"),
          variant: "text", disabled: busy || !!state.operation,
          onClick: () => pull(false),
        },
          h("i", { className: "bi bi-arrow-down" }),
          state.behind > 0 && h("span", { className: "ce-git-sync-count" }, state.behind)),
        state?.isRepo && state.hasRemote && h(IconButton, {
          label: state.ahead > 0 ? t("git.pushAhead", { count: state.ahead }) : t("git.push"),
          variant: "text", disabled: busy,
          onClick: () => act("push", {}),
        },
          h("i", { className: "bi bi-arrow-up" }),
          state.ahead > 0 && h("span", { className: "ce-git-sync-count" }, state.ahead)),
        state?.isRepo && h(IconButton, { label: t("git.more"), variant: "text", disabled: busy, onMouseDown: rememberMenu,
          onClick: (e) => { moreAt.current = { x: e.currentTarget.getBoundingClientRect().left, y: e.currentTarget.getBoundingClientRect().bottom + 2 }; openMoreMenu(e); } },
          h("i", { className: "bi bi-three-dots" })),
        h(IconButton, { label: t("git.refresh"), variant: "text", onClick: refresh },
          h("i", { className: "bi bi-arrow-clockwise" })),
      ),
    ),
    h("div", { className: "ce-git-body" }, body),
    error && h("div", { className: "ce-git-error" }, error),
    state?.isRepo && h("div", { className: "ce-git-commit" },
      h("textarea", {
        className: "ce-git-msg",
        placeholder: t("git.commitPlaceholder"),
        rows: 2,
        value: message,
        onInput: (e) => setMessage(e.target.value),
      }),
      h(Button, {
        variant: "contained",
        disabled: busy || !message.trim() || (!amend && staged.length === 0),
        onClick: commit,
      }, amend ? t("git.amend") : t("git.commit", { count: staged.length })),
    ),
    h(FitMenu, { at: branchMenu?.at ?? null, items: branchItems, onClose: closeMenus, ariaLabel: t("git.branches") }),
    h(FitMenu, { at: moreMenu, items: moreItems, onClose: closeMenus, ariaLabel: t("git.more") }),
    confirmDialog,
    promptDialog,
  );
}
