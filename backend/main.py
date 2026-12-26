import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

import access
import company
import guard
import i18n
import plugin_sources
import plugins
import remote
import restart
import vault
from routers import config, exec, fs, git, mcp, presence, spell, terminal

# Packaged by PyInstaller (desktop.py): bundled data unpacks into _MEIPASS
# with the frontend at its root. In dev, it's the sibling of backend/.
if hasattr(sys, "_MEIPASS"):
    FRONTEND_DIR = Path(sys._MEIPASS) / "frontend"
else:
    FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    plugins.shutdown()  # the processes the plugins started die with the editor (Claude Code's…)
    vault.flush()  # what the assistants did and the vault hasn't heard yet


# no /docs nor /openapi.json: a served editor (access.py) would show its routes to whoever arrives
app = FastAPI(title="Fluxa Code", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(remote.Proxy)  # the assistants that run on the company's server (remote.py) — inside the guard
app.add_middleware(guard.Guard)  # only the editor's own window gets in (guard.py)
app.add_middleware(i18n.LanguageMiddleware)  # the language of the messages (i18n.t) — around the guard's too

app.include_router(config.router, prefix="/api")
app.include_router(fs.router, prefix="/api")
app.include_router(exec.router, prefix="/api")
app.include_router(git.router, prefix="/api")
app.include_router(terminal.router, prefix="/api")
app.include_router(mcp.router, prefix="/api")  # the plugins' tools for the assistants
app.include_router(spell.router, prefix="/api")
app.include_router(presence.router, prefix="/api")  # the pages open, for a plain browser tab
app.include_router(plugins.router, prefix="/api")
app.include_router(plugin_sources.router, prefix="/api")  # Extensions → Available
app.include_router(vault.router, prefix="/api")  # the company's vault: this editor connected to it
app.include_router(company.router, prefix="/api")  # the link that opened this window, and the servers the vault names
app.include_router(restart.router, prefix="/api")  # the window closes and the editor opens again
app.include_router(access.router, prefix="/api")  # an editor served to browsers: each one signs in

# The plugins' files (/plugins/<id>/) and backends (/api/plugins/<id>/).
plugins.mount(app)

# Must be mounted last: it's a catch-all for "/".
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
