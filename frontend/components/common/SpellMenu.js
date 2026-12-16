// The right-click menu of a misspelled word: suggestions, "Add to dictionary",
// "Ignore". A FitMenu, so it stays on screen — measured again when the suggestions
// arrive and make it taller.

import { h, useState, useEffect, useI18n } from "/dist/fluxaway.js";
import { FitMenu } from "./FitMenu.js";
import { suggestionsFor, addToDictionary, ignoreWord } from "./spelling.js";

// at: { cx, cy, word } (where the click was) or null. onDone(): the word list changed.
export function SpellMenu({ at, canAdd = true, onPick, onDone, onClose, onError }) {
  const { t } = useI18n();
  const [suggestions, setSuggestions] = useState(null);

  useEffect(() => {
    if (!at) return undefined;
    let current = true;
    setSuggestions(null);
    suggestionsFor(at.word).then((list) => { if (current) setSuggestions(list); });
    return () => { current = false; };
  }, [at?.cx, at?.cy, at?.word]);

  const items = !at ? [] : [
    ...(suggestions === null ? [{ label: t("common.findingSuggestions"), disabled: true }]
      : suggestions.length ? suggestions.map((s) => ({ label: s, onClick: () => onPick(s) }))
        : [{ label: t("common.noSuggestions"), disabled: true }]),
    { divider: true },
    ...(canAdd ? [{
      label: t("common.addToDictionary"),
      onClick: () => addToDictionary(at.word).then(onDone).catch((err) => onError?.(err.message)),
    }] : []),
    { label: t("common.ignore"), onClick: () => { ignoreWord(at.word); onDone(); } },
  ];

  return h(FitMenu, { at: at && { x: at.cx, y: at.cy }, items, onClose, ariaLabel: t("common.spelling") });
}
