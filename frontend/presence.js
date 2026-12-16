// The page holds a socket while it is open (backend/routers/presence.py). Opened in a plain
// browser tab — a Linux with Firefox alone — the editor has no window of its own to wait
// for: its server ends a little after the last page is closed.

export function stayInTouch() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  let tries = 0;
  const open = () => {
    const ws = new WebSocket(`${proto}://${location.host}/api/presence/ws`);
    ws.onopen = () => { tries = 0; };
    // dropped while the page stays (the machine slept…): back in before the server gives up
    // on it; a server already gone gets a few tries, not one every second forever
    ws.onclose = () => { if (++tries <= 5) setTimeout(open, 1000); };
  };
  open();
}
