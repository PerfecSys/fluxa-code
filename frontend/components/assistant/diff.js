// Line-based diff (LCS) for the assistants' proposed changes (DiffView.js).

const MAX_CELLS = 1_000_000; // ~4 MB of Int32 DP table

// Returns ops [{ type: "ctx" | "add" | "del", text }] — or null when the
// inputs are too large to diff comfortably (caller falls back to plain view).
export function diffLines(oldText, newText) {
  const a = (oldText ?? "").split("\n");
  const b = (newText ?? "").split("\n");
  const m = a.length;
  const n = b.length;
  if (m * n > MAX_CELLS) return null;

  // dp[i][j] = LCS length of a[i:] and b[j:], flattened row-major.
  const width = n + 1;
  const dp = new Int32Array((m + 1) * width);
  for (let i = m - 1; i >= 0; i--) {
    for (let j = n - 1; j >= 0; j--) {
      dp[i * width + j] = a[i] === b[j]
        ? dp[(i + 1) * width + j + 1] + 1
        : Math.max(dp[(i + 1) * width + j], dp[i * width + j + 1]);
    }
  }

  const ops = [];
  let i = 0;
  let j = 0;
  while (i < m && j < n) {
    if (a[i] === b[j]) {
      ops.push({ type: "ctx", text: a[i] });
      i += 1; j += 1;
    } else if (dp[(i + 1) * width + j] >= dp[i * width + j + 1]) {
      ops.push({ type: "del", text: a[i] });
      i += 1;
    } else {
      ops.push({ type: "add", text: b[j] });
      j += 1;
    }
  }
  while (i < m) { ops.push({ type: "del", text: a[i] }); i += 1; }
  while (j < n) { ops.push({ type: "add", text: b[j] }); j += 1; }
  return ops;
}

// Collapse long unchanged runs to `{ type: "skip", count }`, keeping
// `context` lines around each change (VS Code-style folded diff).
export function collapseContext(ops, context = 3) {
  const out = [];
  let run = [];

  const flushRun = (leading, trailing) => {
    if (run.length <= leading + trailing + 1) {
      out.push(...run);
    } else {
      out.push(...run.slice(0, leading));
      out.push({ type: "skip", count: run.length - leading - trailing });
      if (trailing > 0) out.push(...run.slice(run.length - trailing));
    }
    run = [];
  };

  for (const op of ops) {
    if (op.type === "ctx") {
      run.push(op);
      continue;
    }
    if (run.length) flushRun(out.length ? context : 0, context);
    out.push(op);
  }
  if (run.length) flushRun(out.length ? context : 0, 0);
  return out;
}

export function diffStats(ops) {
  let added = 0;
  let removed = 0;
  for (const op of ops) {
    if (op.type === "add") added += 1;
    else if (op.type === "del") removed += 1;
  }
  return { added, removed };
}
