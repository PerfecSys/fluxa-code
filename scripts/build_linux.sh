#!/usr/bin/env bash
# The Linux package, dist/fluxa-code-linux.tar.gz: what the editor runs from (backend,
# frontend, desktop.py — no extension: each person installs theirs), the lock of its Python
# packages and install.sh, which installs it. A release publishes the package and install.sh
# side by side: `curl …/releases/latest/download/install.sh | sh` downloads the package from
# the same release. No Python is compiled here: uv sets it up on the user's machine.
set -euo pipefail
cd "$(dirname "$0")/.."

stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT
dest="$stage/fluxa-code"
mkdir -p "$dest" dist

rsync -a --exclude '__pycache__' --exclude '.config.json' --exclude 'ui-storage.json' \
  backend frontend "$dest/"
cp desktop.py pyproject.toml uv.lock README.md install.sh "$dest/"

tar -czf dist/fluxa-code-linux.tar.gz -C "$stage" fluxa-code
cp install.sh dist/install.sh
echo "✓ dist/fluxa-code-linux.tar.gz ($(du -h dist/fluxa-code-linux.tar.gz | cut -f1)) and dist/install.sh"
