// The command that runs a file (F5), in the spelling of the shell that is open. The path is the
// whole one: the person may have left the workspace's folder (`cd`), and the file is still there.

// A path inside the workspace as that shell names it. In a WSL folder the workspace is the
// share (//wsl.localhost/<distro>/…): a shell inside the distro knows it by its own path.
function shellPath(root, path, kind) {
  const windows = /^[A-Za-z]:[\\/]|^[\\/]{2}/.test(root);
  const full = `${(windows ? root.replace(/\\/g, "/") : root).replace(/\/+$/, "")}/${path}`;
  if (!windows) return full;
  if (kind !== "posix") return full.replace(/\//g, "\\");
  return full.replace(/^\/\/wsl(?:\.localhost|\$)\/[^/]+/i, "");
}

// As one word, with nothing in it for the shell to read ($, `, spaces…). PowerShell takes the
// curly quotes as quotes too.
const QUOTE = {
  posix: (text) => `'${text.replace(/'/g, "'\\''")}'`,
  powershell: (text) => `'${text.replace(/['‘’‚‛]/g, "$&$&")}'`,
  cmd: (text) => `"${text}"`, // a Windows name has no double quote
};

// → the command line, or null for a file this doesn't know how to run.
// kind: "posix" | "powershell" | "cmd" (terminals.activeShell); manifest: cargoManifest's.
export function runCommand({ root, path, kind, manifest = null }) {
  const posix = kind === "posix";
  const word = (file) => QUOTE[kind](shellPath(root, file, kind));
  const file = word(path);
  const python = `${posix ? "python3" : "python"} ${file}`;
  const script = posix ? null : kind === "powershell" ? `& ${file}` : file; // PowerShell only prints a lone string
  return {
    py: python, pyw: python,
    sh: `bash ${file}`, bash: `bash ${file}`, zsh: `zsh ${file}`,
    js: `node ${file}`, mjs: `node ${file}`, cjs: `node ${file}`, ts: `npx tsx ${file}`,
    ps1: `${posix ? "pwsh" : "powershell"} -ExecutionPolicy Bypass -File ${file}`,
    rb: `ruby ${file}`, php: `php ${file}`, lua: `lua ${file}`, pl: `perl ${file}`,
    go: `go run ${file}`, java: `java ${file}`,
    rs: manifest ? `cargo run --manifest-path ${word(manifest)}` : "cargo run",
    bat: script, cmd: script,
  }[path.split(".").pop().toLowerCase()] ?? null;
}

// The Cargo.toml a Rust file belongs to: the nearest one, from its folder up to the
// workspace's. null: none (cargo then looks from where the shell is).
export async function cargoManifest(path) {
  const folders = path.split("/").slice(0, -1);
  const paths = folders.map((_, i) => `${folders.slice(0, folders.length - i).join("/")}/Cargo.toml`).concat("Cargo.toml");
  const res = await fetch("/api/fs/stat", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ paths }),
  }).catch(() => null);
  if (!res?.ok) return null;
  const { files } = await res.json();
  return paths.find((p) => files[p]) ?? null;
}
