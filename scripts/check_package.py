"""Checks an editor server as a package runs it: the release workflow's test of what it built.

    python scripts/check_package.py http://127.0.0.1:8765 <the run's secret>

It waits for the server; it must answer with the secret and refuse without it (backend/guard.py);
and the window's page must load: index.html, every file it names, and every module those import
(followed as the browser does, from app.js to FluxaWay's). A file the package lacks — one git
never had — shows here, not as a blank window.
"""

import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

base, token = sys.argv[1].rstrip("/"), sys.argv[2]


def get(path: str, secret: bool = True) -> tuple[int, bytes]:
    headers = {"Authorization": f"Bearer {token}"} if secret else {}
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, headers=headers), timeout=10) as res:
            return res.status, res.read()
    except urllib.error.HTTPError as err:
        return err.code, err.read()


for _ in range(90):  # the server starting
    try:
        if get("/api/config")[0] == 200:
            break
    except OSError:
        pass
    time.sleep(1)
else:
    sys.exit("FAIL: the server didn't answer")

status = get("/api/config", secret=False)[0]
if status != 403:
    sys.exit(f"FAIL: without the secret the server answered {status}, not 403")

status, page = get("/")
if status != 200:
    sys.exit(f"FAIL: the window's page answered {status}")
# import … from "x" / export … from "x" / import "x" / import("x"): this machine's paths only
IMPORTS = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*)["']((?:/|\./|\.\./)[^"']+\.m?js)["']""")

def local(url: str, page: str) -> str | None:
    """A path the page asks this server for, resolved as the browser does ("./app.js" → "/app.js")."""
    parts = urllib.parse.urlsplit(urllib.parse.urljoin(base + page, url))
    return parts.path if f"{parts.scheme}://{parts.netloc}" == base else None


queue = sorted({path for url in re.findall(r'(?:src|href)="([^"]+)"', page.decode("utf-8"))
                if (path := local(url, "/"))})
seen, missing = set(queue), []
while queue:
    path = queue.pop()
    status, body = get(path)
    if status != 200:
        missing.append(path)
        continue
    if path.endswith((".js", ".mjs")):
        code = re.sub(r"/\*.*?\*/", "", body.decode("utf-8", "replace"), flags=re.S)
        code = re.sub(r"(?m)^\s*//.*$", "", code)  # FluxaWay's examples import what isn't there
        for name in IMPORTS.findall(code):
            target = local(name, path)
            if target and target not in seen:
                seen.add(target)
                queue.append(target)
if missing:
    sys.exit("FAIL: the package lacks files the window's page loads: " + ", ".join(sorted(missing)))
print(f"OK: it answers, without the secret 403, and the {len(seen)} files the page loads are all there")
