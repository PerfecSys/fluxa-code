#!/usr/bin/env bash
# Install a plugin into the user's plugins folder — where the editor finds it (it carries none):
#   Windows (from WSL): %APPDATA%\FluxaCode\plugins\<id>
#   Linux:              ~/.config/FluxaCode/plugins/<id> (or $CE_PLUGINS_DIR)
# The editor loads it on its next start. The plugin: one of the free extensions, by its id (in
# fluxa-code-plugins, beside this repository, or where FLUXA_CODE_PLUGINS says), or any folder
# with a plugin.json — a plugin kept in another repository.
#
#   ./scripts/install_plugin.sh bancos                        → Windows if run from WSL, else Linux
#   ./scripts/install_plugin.sh ../outro-repo/plugins/meu --linux
set -euo pipefail

arg="${1:?usage: install_plugin.sh <id or folder> [--linux]}"
if [ -f "$arg/plugin.json" ]; then
  src="$(cd "$arg" && pwd)"
else
  free="${FLUXA_CODE_PLUGINS:-$(cd "$(dirname "$0")/../.." && pwd)/fluxa-code-plugins}"
  src="$free/plugins/$arg"
fi
[ -f "$src/plugin.json" ] || { echo "$src/plugin.json doesn't exist."; exit 1; }
id="$(basename "$src")"

if [ "${2:-}" != "--linux" ] && command -v cmd.exe >/dev/null; then
  appdata="$(cmd.exe /c 'echo %APPDATA%' 2>/dev/null | tr -d '\r\n')"
  dest="$(wslpath "$appdata")/FluxaCode/plugins/$id"
else
  dest="${CE_PLUGINS_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/FluxaCode/plugins}/$id"
fi

mkdir -p "$(dirname "$dest")"
# the Bíblia's database goes packed (.xz), as in its .zip: the editor unpacks it once
rsync -a --delete --exclude '__pycache__' --exclude 'test_*.py' --exclude 'biblia.sqlite' "$src/" "$dest/"
echo "✓ $id installed in $dest — close and open the editor to load it."
