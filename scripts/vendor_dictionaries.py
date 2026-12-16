#!/usr/bin/env python3
"""Vendors the spell checker's dictionary — no npm, no node.

  frontend/assets/dictionaries/pt-BR/   Hunspell pt-BR (LibreOffice's VERO) for the spell
                                        checker (backend/spellcheck.py)

From jsDelivr (npm "dictionary-pt": VERO pt-BR as plain .aff/.dic files).

    python3 scripts/vendor_dictionaries.py
"""

import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CDN = "https://cdn.jsdelivr.net"
DICTIONARY_PT = "4.0.0"


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "fluxa-code-vendor"})
    with urllib.request.urlopen(req, timeout=60) as res:
        return res.read()


def vendor_dictionaries() -> None:
    out = ROOT / "frontend" / "assets" / "dictionaries" / "pt-BR"
    out.mkdir(parents=True, exist_ok=True)
    print(f"  dictionary-pt@{DICTIONARY_PT}")
    base = f"{CDN}/npm/dictionary-pt@{DICTIONARY_PT}"
    (out / "pt_BR.aff").write_bytes(fetch(f"{base}/index.aff"))
    (out / "pt_BR.dic").write_bytes(fetch(f"{base}/index.dic"))
    (out / "LICENSE").write_bytes(fetch(f"{base}/license"))


if __name__ == "__main__":
    print("Dicionários:")
    vendor_dictionaries()
    print("ok")
