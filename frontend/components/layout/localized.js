// A plugin.json text: a string, or one per language ({ "pt-BR": "…", "en": "…" }) —
// the interface's, else its language's, else English, else the first.
export function localized(value, locale) {
  if (!value || typeof value === "string") return value;
  const language = locale.split("-")[0];
  return value[locale] ?? Object.entries(value).find(([k]) => k.split("-")[0] === language)?.[1]
    ?? value.en ?? Object.values(value)[0];
}
