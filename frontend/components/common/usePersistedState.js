import { useState, useEffect } from "/dist/fluxaway.js";

// Like useState, but seeded from localStorage and written back on every
// change. Unlike FluxaWay's useLocalStorage, the setter is plain useState, so
// functional updates always see the latest value — required for rapid
// update bursts like drag-resizing, where several updates land between
// re-renders and a closure-based setter would drop all but the last one.
export function usePersistedState(key, initial) {
  const [value, setValue] = useState(() => {
    try {
      const raw = localStorage.getItem(key);
      return raw !== null ? JSON.parse(raw) : initial;
    } catch {
      return initial;
    }
  });

  useEffect(() => {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* quota */ }
  }, [value]);

  return [value, setValue];
}
