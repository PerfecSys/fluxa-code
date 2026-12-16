// What is wrong in the open file, for the margin's marks and the toolbar's "Check syntax".
// Python (ruff, or ast + pyflakes), YAML (PyYAML) and SQL (sqlparse) are read by the backend;
// JSON, JavaScript and CSS here. What is an error in JavaScript and CSS is the word of
// Prettier's own parsers (Babel and PostCSS, the ones Format uses): they follow the languages.

import { t } from "../../i18n.js";
import { hasConflictMarkers } from "./conflicts.js";
import { loadModule } from "./formatters.js";

// The languages lintCode reads.
export const LINTED = new Set(["python", "yaml", "sql", "application/json", "javascript", "css"]);

// → [{ line, col, message, severity }], 1-based. Others: no linting.
export async function lintCode(code, language) {
  if (!code.trim()) return [];
  if (hasConflictMarkers(code)) return []; // a file mid-merge: the conflict bar says what matters
  if (language === "python" || language === "yaml" || language === "sql") return lintInBackend(code, language);
  if (language === "application/json") return lintJson(code);
  if (language === "javascript") return lintJavaScript(code);
  if (language === "css") return lintCss(code);
  return [];
}

// The toolbar's "Check syntax": the first of the margin's errors (its warnings aren't errors).
export async function checkSyntax(code, language) {
  const error = (await lintCode(code, language)).find((d) => d.severity !== "warning");
  return error
    ? { ok: false, diagnostics: [{ ...error, message: t("editor.errorAtLine", { line: error.line ?? 1, message: error.message }) }] }
    : { ok: true, diagnostics: [] };
}

async function lintInBackend(code, language) {
  const res = await fetch("/api/fs/lint", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code, language }),
  });
  if (!res.ok) throw new Error(res.statusText); // the margin shows nothing; the toolbar's check says it failed
  return (await res.json()).diagnostics ?? [];
}

// --- JSON ------------------------------------------------------------------

// "…at position 123" → 1-based line/col in `code`.
function jsonErrorPosition(message, code) {
  const match = message.match(/position (\d+)/);
  if (!match) return { line: 1, col: 1 };
  const before = code.slice(0, Number(match[1])).split("\n");
  return { line: before.length, col: before[before.length - 1].length + 1 };
}

function lintJson(code) {
  try {
    JSON.parse(code);
    return [];
  } catch (err) {
    const { line, col } = jsonErrorPosition(String(err.message), code);
    return [{ line, col, message: String(err.message), severity: "error" }];
  }
}

// --- JavaScript and CSS: the parsers' errors ---------------------------------

// "CssSyntaxError: Unclosed block (1:1)" + a code frame → "Unclosed block"
const plainMessage = (message) => String(message).split("\n")[0].replace(/^\w*Error: /, "").replace(/ \(\d+:\d+\)$/, "");

// What a parser throws. Without a place in the file it isn't about the code (the parser didn't
// load, a bug in it): the check failed, rather than "line 1 is wrong".
function thrownError(err) {
  const at = err?.loc?.start;
  if (!at) throw err;
  return { line: at.line, col: at.column, message: plainMessage(err.message), severity: "error" };
}

// Babel reads every file as a module first: what only strict mode forbids is fine in a script.
const STRICT_ONLY = /^(Strict|ParamDupe$|UnexpectedReservedWord$)/;

async function lintJavaScript(code) {
  const { parsers } = await loadModule("/assets/prettier/plugins/babel.mjs");
  let ast;
  try {
    ast = await parsers.babel.parse(code, {});
  } catch (err) {
    return [thrownError(err)];
  }
  // an error Babel can read past (a const without a value, a name declared twice…) comes in the tree
  const { body = [], directives = [] } = ast.program ?? {};
  const strict = body.some((node) => /^(Import|Export)\w*Declaration$/.test(node.type))
    || directives.some((d) => d.value?.value === "use strict");
  const errors = (ast.errors ?? []).map((e) => ({
    line: e.loc?.line ?? 1,
    col: (e.loc?.column ?? 0) + 1,
    message: plainMessage(e.message),
    severity: !strict && STRICT_ONLY.test(e.reasonCode) ? "warning" : "error",
  }));
  return [...errors, ...invalidRegExps(ast.program), ...jshintFindings(code)];
}

// Babel leaves the inside of a regular expression alone; the browser is who runs it.
function invalidRegExps(node, found = []) {
  if (node?.type === "RegExpLiteral") {
    try {
      new RegExp(node.pattern, node.flags);
    } catch (err) {
      const { line = 1, column = 0 } = node.loc?.start ?? {};
      found.push({ line, col: column + 1, message: err.message, severity: "error" });
    }
    return found;
  }
  for (const child of Object.values(node ?? {})) {
    if (Array.isArray(child)) child.forEach((c) => c?.type && invalidRegExps(c, found));
    else if (child?.type) invalidRegExps(child, found);
  }
  return found;
}

// JSHint, for what a parser doesn't see: names nobody defines, a constant that gets a new value…
// It stops at ES2020, so it only speaks about a file it could read: an E code that isn't one of
// these means it got lost in newer syntax, and then nothing it says is worth showing.
const JSHINT_READS_ON = new Set(["E011", "E012", "E013", "E016", "E056"]);
// answered above (declared twice, no value, octals, regular expressions, what is unexpected),
// and "only in ES…"
const JSHINT_SKIPPED = new Set(["E011", "E012", "E016", "W024", "W052", "W104", "W115", "W119"]);

function jshintFindings(code) {
  if (!window.JSHINT) return [];
  window.JSHINT(code, {
    esversion: 11, module: true, asi: true, expr: true,
    undef: true, browser: true, devel: true, node: true, maxerr: 10000,
    laxbreak: true, // a line may begin with ? or &&: Format writes them so
  });
  const found = (window.JSHINT.errors ?? []).filter(Boolean);
  if (found.some((e) => e.code?.startsWith("E") && !JSHINT_READS_ON.has(e.code))) return [];
  return found.filter((e) => {
    if (JSHINT_SKIPPED.has(e.code)) return false;
    // its list of the browser's names is old: this browser knows the ones there are
    if (e.code === "W117") return !Object.hasOwn(window, e.a);
    // "used before it was declared": true of a class or a let, not of a function
    if (e.code === "E056") return !/function/.test(e.b);
    return true;
  }).map((e) => ({
    line: e.line,
    col: e.character,
    message: e.reason,
    severity: e.code?.startsWith("E") ? "error" : "warning",
  }));
}

async function lintCss(code) {
  const { parsers } = await loadModule("/assets/prettier/plugins/postcss.mjs");
  let root;
  try {
    root = await parsers.css.parse(code, {});
  } catch (err) {
    return [thrownError(err)];
  }
  const found = [];
  checkCssBlock(root, false, (node, key, vars, severity = "warning") => {
    const { line = 1, column = 1 } = node.source?.start ?? {};
    found.push({ line, col: column, message: t(key, vars), severity });
  });
  return found;
}

// A value, or a selector, written for one browser (or one of the old IE's hacks): no other
// browser knows it, and it isn't wrong.
const VENDOR = /(^|[^\w-])-(webkit|moz|ms|o)-|progid:|\\/i;
// CSS Modules' own selectors
const CSS_MODULES = /:(global|local|export|import)\b/;

let scratchSheet = null;
// Does this browser read the selector? Inside a rule (or @scope) it may begin with a combinator.
function selectorIsKnown(selector, nested) {
  scratchSheet ??= new CSSStyleSheet();
  scratchSheet.replaceSync(nested ? `a{${selector}{}}` : `${selector}{}`);
  const [rule] = scratchSheet.cssRules;
  return nested ? rule?.cssRules.length > 0 : !!rule;
}

// What PostCSS lets through: it reads the shape of the file, not the words in it. Which words
// exist is the browser's answer (CSS.supports), so the list never gets old. Only in a style
// rule: the at-rules' own blocks (@font-face, @property, @page…) have words of their own.
function checkCssBlock(block, nested, report) {
  const seen = new Map(); // property → its value, in this block
  let last = null;
  for (const node of block.nodes ?? []) {
    if (node.type === "css-decl" && nested) {
      const { prop } = node;
      const name = prop.toLowerCase();
      const value = node.raws?.value;
      const custom = prop.startsWith("--");
      if (value === "" && !custom) report(node, "editor.css.noValue", { name: prop }, "error");
      else if (!custom && !VENDOR.test(name)) {
        if (!CSS.supports(name, "inherit")) report(node, "editor.css.unknownProperty", { name: prop });
        else if (value && !VENDOR.test(value) && !CSS.supports(name, value)) report(node, "editor.css.unknownValue", { name: prop, value });
      }
      // twice in a row with another value is a fallback for older browsers
      if (!custom && seen.has(name) && (last !== name || seen.get(name) === value)) report(node, "editor.css.duplicateProperty", { name: prop });
      seen.set(name, value);
      last = name;
    } else if (node.type === "css-rule") {
      const selector = node.raws?.selector ?? "";
      const modules = CSS_MODULES.test(selector);
      if (selector && !modules && !VENDOR.test(selector.replaceAll(":", " ")) && !selectorIsKnown(selector, nested)) {
        report(node, "editor.css.unknownSelector", { selector });
      }
      if (!node.nodes?.length) report(node, "editor.css.emptyRule");
      else if (!/^\s*:(export|import)\b/.test(selector)) checkCssBlock(node, true, report);
    } else if (node.type === "css-atrule" && node.nodes && !/keyframes$/i.test(node.name)) {
      checkCssBlock(node, nested || /^scope$/i.test(node.name), report);
    }
  }
}
