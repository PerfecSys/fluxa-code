// What the editor itself can format (the Format button, Shift+Alt+F): SQL and JSON by the
// backend, Python by ruff (backend), JavaScript/TypeScript/CSS/HTML by Prettier in the
// browser — its ESM build in assets/prettier, loaded the first time it is needed. A plugin's
// formatter (registerFormatter) comes before any of these.

export const FORMATTABLE = new Set(["sql", "application/json", "python", "javascript", "text/typescript", "css", "htmlmixed"]);

// CodeMirror mode → Prettier parser and the plugins it needs (estree prints babel/typescript;
// html embeds scripts and styles)
const PRETTIER = {
  javascript: { parser: "babel", plugins: ["babel", "estree"] },
  "text/typescript": { parser: "typescript", plugins: ["typescript", "estree"] },
  css: { parser: "css", plugins: ["postcss"] },
  htmlmixed: { parser: "html", plugins: ["html", "babel", "estree", "postcss"] },
};

export const prettierHandles = (language) => language in PRETTIER;

const loaded = {}; // module path → promise of its default export
export const loadModule = (path) => (loaded[path] ??= import(path).then((m) => m.default ?? m, (err) => {
  delete loaded[path]; // the server was away for a moment: the next one tries again
  throw err;
}));

// The formatted text; a syntax error throws with Prettier's message (line and column in it).
export async function formatWithPrettier(code, language, { tabSize = 4, path = "" } = {}) {
  const spec = PRETTIER[language];
  if (!spec) throw new Error(`Prettier não formata ${language}`);
  const [prettier, ...plugins] = await Promise.all([
    loadModule("/assets/prettier/standalone.mjs"),
    ...spec.plugins.map((name) => loadModule(`/assets/prettier/plugins/${name}.mjs`)),
  ]);
  return prettier.format(code, {
    parser: spec.parser,
    plugins,
    filepath: path || undefined,
    tabWidth: tabSize,
    useTabs: false,
    printWidth: 100,
  });
}
