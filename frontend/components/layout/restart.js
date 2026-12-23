// The editor opening again by itself (backend/restart.py), for the extensions just installed. Asked
// for from screens with no file open in them: nothing there is waiting to be saved.

import { useEffect, useState } from "/dist/fluxaway.js";

// Whether this window can: null while it isn't known, false in one the person has to close.
export function useCanRestart() {
  const [can, setCan] = useState(null);
  useEffect(() => {
    fetch("/api/restart").then((r) => r.json()).then((d) => setCan(d.can === true)).catch(() => setCan(false));
  }, []);
  return can;
}

export async function restartEditor() {
  const res = await fetch("/api/restart", { method: "POST" });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "");
}
