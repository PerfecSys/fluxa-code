// The page's localStorage, kept on the server too (/api/config/storage). The desktop
// window forgets its own when it closes — WebView2 in private mode, and a new port, so a
// new origin, at every launch — and with it the panels' sizes, the open tabs, the
// toolbar switches… Every key, the plugins' included, is restored before the app renders
// and written back as it changes.

const pending = new Map(); // key → value, or null when removed
let clearAll = false;
let timer = null;

function flush() {
  clearTimeout(timer);
  timer = null;
  if (!pending.size && !clearAll) return;
  const body = JSON.stringify({ changes: Object.fromEntries(pending), clear: clearAll });
  pending.clear();
  clearAll = false;
  // keepalive: the last changes still go out while the window closes
  fetch("/api/config/storage", {
    method: "POST", headers: { "Content-Type": "application/json" }, body, keepalive: true,
  }).catch(() => { /* the next change sends its own */ });
}

function later() {
  timer ??= setTimeout(flush, 400);
}

export async function keepStorage() {
  let local, saved;
  try {
    local = window.localStorage;
    saved = await (await fetch("/api/config/storage")).json();
  } catch {
    return; // no storage, or no server copy: the browser's own is all there is
  }
  // The server's copy wins: it is the latest of every window.
  for (const [key, value] of Object.entries(saved)) {
    try { local.setItem(key, value); } catch { /* quota */ }
  }
  // Keys only this browser has (kept before this version): up to the server.
  for (let i = 0; i < local.length; i++) {
    const key = local.key(i);
    if (!(key in saved)) pending.set(key, local.getItem(key));
  }
  if (pending.size) later();

  const { setItem, removeItem, clear } = Storage.prototype;
  Storage.prototype.setItem = function (key, value) {
    setItem.call(this, key, value);
    if (this === local) { pending.set(String(key), String(value)); later(); }
  };
  Storage.prototype.removeItem = function (key) {
    removeItem.call(this, key);
    if (this === local) { pending.set(String(key), null); later(); }
  };
  Storage.prototype.clear = function () {
    clear.call(this);
    if (this === local) { pending.clear(); clearAll = true; later(); }
  };
  addEventListener("pagehide", flush);
}
