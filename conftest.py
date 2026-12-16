"""The backend's modules are imported by their short names (as desktop.py does).

No extension loads in the editor's tests — never the user's own folder of them (the free
extensions are tested in their repository, fluxa-code-plugins, which loads this one).
"""

import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
os.environ["CE_PLUGINS_DIR"] = str(Path(tempfile.gettempdir()) / "ce-tests-no-user-plugins")
# nor what this machine's administrator set for its editors (backend/vault.py)
os.environ["CE_MANAGED"] = str(Path(tempfile.gettempdir()) / "ce-tests-no-managed.json")

import guard  # noqa: E402 — after the path above

# TestClient's requests say Host: testserver; to the guard, a local name in the tests alone
guard.LOCAL_HOSTS.add("testserver")
