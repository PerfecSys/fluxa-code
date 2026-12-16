"""The editor's pages say they are open: each holds a websocket while it is.

A window of the editor's own (WebView2, a Chrome --app window) ends desktop.py when it
closes. A plain browser tab (a Linux with Firefox alone) ends nothing: there desktop.py waits
here until the pages are gone, and the server ends with them.
"""

import threading

from fastapi import APIRouter, WebSocket

router = APIRouter(prefix="/presence", tags=["presence"])

_changed = threading.Condition()  # the server's loop counts, desktop.py's main thread waits
_open = 0  # pages holding the socket now
_seen = False  # any page, ever


def _count(step: int) -> None:
    global _open, _seen
    with _changed:
        _open += step
        _seen = True
        _changed.notify_all()


@router.websocket("/ws")
async def presence_ws(ws: WebSocket):
    await ws.accept()
    _count(1)
    try:
        while (await ws.receive())["type"] != "websocket.disconnect":
            pass  # the page sends nothing: the socket being open is the message
    finally:
        _count(-1)


def wait_until_closed(first: float = 120, grace: float = 10) -> None:
    """Back when the pages are all closed: none `grace` seconds after the last one went (a
    page reloading, or back from a dropped socket, is in again sooner), or none at all within
    `first` seconds (the tab never opened)."""
    with _changed:
        if not _changed.wait_for(lambda: _seen, first):
            return
        while True:
            _changed.wait_for(lambda: _open == 0)
            if not _changed.wait_for(lambda: _open > 0, grace):
                return
