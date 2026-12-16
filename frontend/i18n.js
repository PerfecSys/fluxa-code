// The interface's language. One store (FluxaWay's createI18n) for the whole editor:
// app.js provides its translator to the tree (components read it with useI18n()),
// code outside components uses t() from here, and plugins add their own messages.
// Portuguese is the source: a key missing in English shows the Portuguese text.

import { createI18n, matchLocale, FX_MESSAGES } from "/dist/fluxaway.js";
import fluxawayPtBR from "/dist/locales/pt-BR.js";
import ptBR from "./locales/pt-BR.js";
import en from "./locales/en.js";

export const LOCALES = ["pt-BR", "en"];

export const i18n = createI18n({
  locale: "pt-BR",
  fallback: "pt-BR",
  // FluxaWay's own component texts first, the editor's after (a later one wins)
  messages: { "pt-BR": [fluxawayPtBR, ptBR], en: [FX_MESSAGES, en] },
});

// The config's "language": "auto" follows the system (English when it isn't one we have).
export function applyLanguage(setting) {
  i18n.setLocale(LOCALES.includes(setting) ? setting : matchLocale(LOCALES, undefined, "en"));
  document.documentElement.lang = i18n.locale;
}

export const t = (key, vars) => i18n.t(key, vars);
