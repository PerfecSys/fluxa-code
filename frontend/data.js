// Static data: language catalog (CodeMirror modes), extension map, and
// default system prompt.

// Options for the editor's language select. Values are CodeMirror modes/MIMEs
// whose scripts index.html loads (plus text/plain, which needs none).
export const LANGUAGES = [
  { value: "text/plain", label: "Texto" },
  { value: "python", label: "Python" },
  { value: "javascript", label: "JavaScript" },
  { value: "application/json", label: "JSON" },
  { value: "css", label: "CSS" },
  { value: "htmlmixed", label: "HTML" },
  { value: "xml", label: "XML" },
  { value: "markdown", label: "Markdown" },
  { value: "go", label: "Go" },
  { value: "rust", label: "Rust" },
  { value: "shell", label: "Shell" },
  { value: "yaml", label: "YAML" },
  { value: "sql", label: "SQL" },
  { value: "dockerfile", label: "Dockerfile" },
  { value: "text/x-java", label: "Java" },
  { value: "text/x-kotlin", label: "Kotlin" },
  { value: "text/x-csrc", label: "C" },
  { value: "text/x-c++src", label: "C++" },
  { value: "text/x-csharp", label: "C#" },
  { value: "text/typescript", label: "TypeScript" },
  { value: "php", label: "PHP" },
  { value: "lua", label: "Lua" },
  { value: "perl", label: "Perl" },
  { value: "powershell", label: "PowerShell" },
  { value: "toml", label: "TOML" },
  { value: "properties", label: "INI / Properties" },
];

// Mode → label for the status bar (plain text's is the interface's; an image shows its own)
export const LANGUAGE_LABELS = Object.fromEntries(LANGUAGES.map((l) => [l.value, l.label]));

// what opens as a picture (ImageView), not as text
const IMAGE_EXTENSIONS = new Set(["png", "jpg", "jpeg", "gif", "webp", "bmp", "ico", "avif"]);
export function isImagePath(path) {
  const ext = path.split("/").pop()?.split(".").pop()?.toLowerCase() ?? "";
  return IMAGE_EXTENSIONS.has(ext);
}

export const LANGUAGE_BY_EXTENSION = {
  py: "python",
  pyw: "python",
  js: "javascript",
  mjs: "javascript",
  cjs: "javascript",
  jsx: "javascript",
  ts: "text/typescript",
  tsx: "text/typescript",
  mts: "text/typescript",
  cts: "text/typescript",
  php: "php",
  lua: "lua",
  pl: "perl",
  pm: "perl",
  ps1: "powershell",
  psm1: "powershell",
  psd1: "powershell",
  properties: "properties",
  cfg: "properties",
  json: "application/json",
  jsonc: "application/json",
  css: "css",
  html: "htmlmixed",
  htm: "htmlmixed",
  vue: "htmlmixed",
  xml: "xml",
  svg: "xml",
  xsl: "xml",
  md: "markdown",
  markdown: "markdown",
  go: "go",
  rs: "rust",
  kt: "text/x-kotlin",
  kts: "text/x-kotlin",
  java: "text/x-java",
  c: "text/x-csrc",
  h: "text/x-csrc",
  cpp: "text/x-c++src",
  cc: "text/x-c++src",
  hpp: "text/x-c++src",
  cs: "text/x-csharp",
  sh: "shell",
  bash: "shell",
  zsh: "shell",
  yml: "yaml",
  yaml: "yaml",
  sql: "sql",
  txt: "text/plain",
  log: "text/plain",
  ini: "properties",
  conf: "properties",
  toml: "toml",
  env: "properties",
  csv: "text/plain",
  lock: "text/plain",
  gitignore: "text/plain",
};

export function languageForPath(path) {
  const name = path.split("/").pop()?.toLowerCase() ?? "";
  if (name === "dockerfile" || name.startsWith("dockerfile.")) return "dockerfile";
  if (name === "makefile") return "shell";
  const ext = name.split(".").pop() ?? "";
  return LANGUAGE_BY_EXTENSION[ext] ?? "text/plain";
}
