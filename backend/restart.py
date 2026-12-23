"""Opening the editor again by itself: what an extension just installed waits for (its server
side loads when the editor starts).

    GET  /api/restart    {"can"}   whether this editor can (its window is its own: desktop.py)
    POST /api/restart    the window closes and the editor opens again, on the same folder

The page asks for it only from a screen with no file open in it: nothing is asked here about what
wasn't saved. A window that isn't the editor's own — a tab of the person's browser, a browser on an
editor served from a server — is theirs to close: there, the page says so.
"""

import threading
from collections.abc import Callable

from fastapi import APIRouter

import vault
from i18n import http_error

router = APIRouter(prefix="/restart", tags=["restart"])

close: Callable[[], None] | None = None  # desktop.py's: closes the window, which ends the process
wanted = False  # the window closed to open again: desktop.py starts the editor before it ends


def can() -> bool:
    return close is not None and not (vault.managed() or {}).get("server")


@router.get("")
def state():
    return {"can": can()}


@router.post("")
def restart():
    global wanted
    if not can():
        raise http_error(409, "restart.byHand")
    wanted = True
    threading.Timer(0.3, close).start()  # after this answer is on its way
    return {"restarting": True}
