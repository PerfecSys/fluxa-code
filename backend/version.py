"""The editor's version, and whether a newer one has been released.

The version comes from app_identity.json beside the bundle (the build scripts write it)
or, in development, from pyproject.toml. The latest release is GitHub's (the public
repository's releases page); the answer is cached for hours and an offline machine just
hears no news.
"""

import json
import os
import re
import sys
import threading
import time
from pathlib import Path

import httpx

import tls

RELEASES_REPO = "PerfecSys/fluxa-code"
RELEASES_URL = f"https://github.com/{RELEASES_REPO}/releases"
# CE_RELEASES_API: another address for the "latest release" JSON (the tests' own server)
LATEST_API = os.environ.get("CE_RELEASES_API") or f"https://api.github.com/repos/{RELEASES_REPO}/releases/latest"
CACHE_SECONDS = 6 * 3600

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def current() -> str:
    try:
        data = json.loads((BASE_DIR / "app_identity.json").read_text(encoding="utf-8"))
        if data.get("version"):
            return str(data["version"])
    except (OSError, ValueError):
        pass
    try:
        match = re.search(r'^version = "([^"]+)"', (BASE_DIR / "pyproject.toml").read_text(encoding="utf-8"), re.M)
        if match:
            return match.group(1)
    except OSError:
        pass
    return "0.0.0"


def parse(version: str) -> tuple[int, ...]:
    """"v1.2.3-beta" → (1, 2, 3); what isn't a number is ignored."""
    return tuple(int(n) for n in re.findall(r"\d+", version or "")[:3]) or (0,)


def is_newer(latest: str, installed: str) -> bool:
    return parse(latest) > parse(installed)


def fetch_latest() -> tuple[str | None, str | None]:
    """(version, page) of the latest release on GitHub; None when there is none."""
    res = httpx.get(LATEST_API, verify=tls.context(), timeout=5, follow_redirects=True,
                    headers={"Accept": "application/vnd.github+json", "User-Agent": "fluxa-code"})
    if res.status_code == 404:
        return None, None
    res.raise_for_status()
    data = res.json()
    tag = str(data.get("tag_name") or "").lstrip("vV")
    return tag or None, data.get("html_url") or RELEASES_URL


_cache = {"at": 0.0, "latest": None, "url": None}
_lock = threading.Lock()


def check(force: bool = False) -> dict:
    """{version, latest, url, newer}; the network is asked at most every CACHE_SECONDS
    (force: now), and never blocks a failure on the user — offline means no news."""
    installed = current()
    with _lock:
        if force or time.time() - _cache["at"] > CACHE_SECONDS:
            try:
                latest, url = fetch_latest()
            except (httpx.HTTPError, ValueError):
                latest, url = None, None
            _cache.update(at=time.time(), latest=latest, url=url)
        latest, url = _cache["latest"], _cache["url"]
    return {"version": installed, "latest": latest, "url": url or RELEASES_URL,
            "newer": bool(latest and is_newer(latest, installed))}
