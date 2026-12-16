// Spell checking shared by the plugins' editors (the Documentos plugin's spell.js) and the
// Claude Code prompt box: the backend's dictionary (Hunspell pt-BR + the dicionario.txt
// word lists, /api/spell). Each word is looked up once per session; "Ignorar" lasts until
// the editor closes.

import { t } from "../../i18n.js";

export const WORD = /[A-Za-zÀ-ÖØ-öø-ÿ]+(?:['’-][A-Za-zÀ-ÖØ-öø-ÿ]+)*/g;

const known = new Map(); // word → true (right) | false (wrong)
const ignored = new Set();
let language = "pt-BR"; // of the document being checked
const unsupported = new Set(); // languages without a dictionary

// The language of what's being checked (a book's "idioma"); pt-BR has a dictionary.
export function setSpellingLanguage(lang) {
  language = lang || "pt-BR";
}

export function isWrong(word) {
  return known.get(word) === false && !ignored.has(word);
}

export function acceptWord(word) {
  known.set(word, true);
}

export function ignoreWord(word) {
  ignored.add(word);
}

// One switch for every place (the ABC✓ button of the document editor's toolbar).
export function spellingEnabled() {
  try { return localStorage.getItem("ce-book-spell") !== "off"; } catch { return true; }
}

export function setSpellingEnabled(on) {
  try { localStorage.setItem("ce-book-spell", on ? "on" : "off"); } catch { /* private mode */ }
}

// Look up the words not seen yet. → true when checked, false when the language has no
// dictionary, null when the backend couldn't answer (try again on the next change).
export async function lookUp(words) {
  if (unsupported.has(language)) return false;
  const unknown = [...new Set(words)].filter((w) => !known.has(w));
  for (let i = 0; i < unknown.length; i += 4000) {
    const batch = unknown.slice(i, i + 4000);
    const res = await fetch("/api/spell", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ words: batch, lang: language }),
    }).catch(() => null);
    if (!res?.ok) return null;
    const data = await res.json();
    if (!data.supported) { unsupported.add(language); return false; }
    const wrong = new Set(data.wrong);
    for (const w of batch) known.set(w, !wrong.has(w));
  }
  return true;
}

export async function suggestionsFor(word) {
  const res = await fetch(`/api/spell/suggest?word=${encodeURIComponent(word)}`).catch(() => null);
  return res?.ok ? (await res.json()).suggestions : [];
}

// Into the open folder's dicionario.txt (a book's), else the user's own word list.
export async function addToDictionary(word) {
  const res = await fetch("/api/spell/dictionary", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ word }),
  });
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail ?? t("common.saveWordFailed"));
  acceptWord(word);
}
