"""A page → PDF: a headless Edge/Chrome opens it and prints it (Page.printToPDF with the
page's own CSS size), driven over the DevTools protocol. Edge ships with every Windows
10/11, so the exe needs no extra dependency; elsewhere Chrome/Chromium.

Plugins use print_to_pdf (the Livro's book, the Relatórios' reports).
"""

import asyncio
import base64
import contextlib
import glob
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from websockets.asyncio.client import connect

from i18n import t
from wsl_utils import NO_WINDOW


class PdfError(Exception):
    pass


def find_browser() -> str | None:
    override = os.environ.get("CE_BROWSER")
    if override and Path(override).exists():
        return override
    if os.name == "nt":
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local = os.environ.get("LOCALAPPDATA", "")
        candidates = [
            rf"{pf86}\Microsoft\Edge\Application\msedge.exe",
            rf"{pf}\Microsoft\Edge\Application\msedge.exe",
            rf"{pf}\Google\Chrome\Application\chrome.exe",
            rf"{local}\Google\Chrome\Application\chrome.exe",
        ]
        return next((c for c in candidates if c and Path(c).exists()), None)
    found = next(
        (path for name in ("chromium", "chromium-browser", "google-chrome", "microsoft-edge")
         if (path := shutil.which(name))),
        None,
    )
    if found:
        return found
    # Dev machines: the Chromium Playwright downloads (newest first).
    builds = glob.glob(str(Path.home() / ".cache/ms-playwright/chromium-*/chrome-linux*/chrome"))
    return max(builds, default=None)


async def _devtools_url(profile: Path, proc: subprocess.Popen, timeout: float = 20) -> str:
    """The browser writes its DevTools port to <profile>/DevToolsActivePort. A launcher
    that exits with 0 may have handed over to a relaunched browser: keep waiting."""
    marker = profile / "DevToolsActivePort"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        code = proc.poll()
        if code not in (None, 0):
            raise PdfError(t("pdf.browserClosed", code=f"{code:#x}"))
        try:
            port, path = marker.read_text().split("\n")[:2]
            return f"ws://127.0.0.1:{port.strip()}{path.strip()}"
        except (OSError, ValueError):
            await asyncio.sleep(0.1)
    raise PdfError(t("pdf.noAnswer"))


class _Cdp:
    """Minimal DevTools client: one request in flight at a time, events ignored."""

    def __init__(self, ws):
        self.ws = ws
        self.next_id = 0

    async def send(self, method: str, params: dict | None = None, session: str | None = None) -> dict:
        self.next_id += 1
        msg = {"id": self.next_id, "method": method, "params": params or {}}
        if session:
            msg["sessionId"] = session
        await self.ws.send(json.dumps(msg))
        while True:
            reply = json.loads(await self.ws.recv())
            if reply.get("id") != self.next_id:
                continue
            if "error" in reply:
                raise PdfError(f"{method}: {reply['error'].get('message')}")
            return reply.get("result", {})


# A page with nothing to wait for: loaded, and its fonts too.
LOADED = "document.readyState === 'complete' && document.fonts.status === 'loaded' ? 'ready' : null"


async def print_to_pdf(url: str, ready: str = LOADED, timeout: float = 300, slow: str | None = None) -> bytes:
    """url printed to PDF once the JavaScript expression `ready` gives "ready" (a text
    starting with "error:" fails with the rest of it; anything else: wait). slow: the error
    when timeout seconds go by (else a general one)."""
    exe = find_browser()
    if not exe:
        raise PdfError(t("pdf.noBrowser"))
    profile = Path(tempfile.mkdtemp(prefix="ce-pdf-"))
    # Launched from Explorer, Windows 11 sets __COMPAT_LAYER=DetectorsAppHealth; Edge
    # then relaunches itself without it and the first process exits at once.
    env = {k: v for k, v in os.environ.items() if k.upper() != "__COMPAT_LAYER"}
    # CE_PDF_ARGS: more of the browser's switches — the Portal's container needs --no-sandbox (no
    # user namespaces there; the page it prints loads and runs nothing)
    extra = os.environ.get("CE_PDF_ARGS", "").split()
    proc = subprocess.Popen(
        [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
         "--disable-extensions", *extra, "--remote-debugging-port=0", f"--user-data-dir={profile}", "about:blank"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=NO_WINDOW, env=env,
    )
    try:
        async with connect(await _devtools_url(profile, proc), max_size=None, ping_interval=None) as ws:
            cdp = _Cdp(ws)
            try:
                return await _print(cdp, url, ready, timeout, slow)
            finally:
                # through the protocol: it reaches a relaunched browser too, not just `proc`
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(ws.send(json.dumps({"id": 0, "method": "Browser.close"})), 5)
    finally:
        proc.kill()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            pass
        shutil.rmtree(profile, ignore_errors=True)


async def _print(cdp: _Cdp, url: str, ready: str, timeout: float, slow: str) -> bytes:
    target = (await cdp.send("Target.createTarget", {"url": "about:blank"}))["targetId"]
    session = (await cdp.send("Target.attachToTarget", {"targetId": target, "flatten": True}))["sessionId"]
    await cdp.send("Page.navigate", {"url": url}, session)

    deadline = time.monotonic() + timeout
    while True:
        state = (await cdp.send("Runtime.evaluate", {
            "expression": ready, "returnByValue": True,
        }, session)).get("result", {}).get("value")
        if state == "ready":
            break
        if isinstance(state, str) and state.startswith("error:"):
            raise PdfError(state[len("error:"):].strip())
        if time.monotonic() > deadline:
            raise PdfError(slow or t("pdf.slow"))
        await asyncio.sleep(0.3)

    stream = (await cdp.send("Page.printToPDF", {
        "preferCSSPageSize": True, "printBackground": True, "transferMode": "ReturnAsStream",
    }, session))["stream"]
    chunks = []
    while True:
        part = await cdp.send("IO.read", {"handle": stream, "size": 1 << 20}, session)
        data = part.get("data", "")
        chunks.append(base64.b64decode(data) if part.get("base64Encoded") else data.encode("latin-1"))
        if part.get("eof"):
            break
    await cdp.send("IO.close", {"handle": stream}, session)
    return b"".join(chunks)
