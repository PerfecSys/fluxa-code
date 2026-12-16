#!/usr/bin/env bash
# Build FluxaCode.exe from WSL by driving the WINDOWS-side Python (py.exe).
#
# PyInstaller can't cross-compile, so the build must run on Windows. This
# script copies the sources to a folder on the C: drive (venv/pip misbehave on
# \\wsl$ UNC paths), creates a Windows venv there, installs the deps and runs
# PyInstaller. Result: C:\Users\<user>\fluxa-code-build\dist\FluxaCode.exe
#
# `build_windows.sh teste` builds FluxaCodeTeste.exe in the same folder instead: its own
# data folder (%APPDATA%\FluxaCodeTeste: config, plugins, log), its own Explorer menu
# entry and terminal command (cfx-teste), its own company file
# (%PROGRAMDATA%\FluxaCodeTeste\managed.json) — the editor as a new user gets it, beside the
# everyday one. It, not the everyday exe, takes CE_MANAGED (the labs' profiles).
#
# `build_windows.sh instalador` builds the release: FluxaCode as a folder (onedir — it opens
# faster than the single exe, which unpacks itself to %TEMP% on every launch) and its installer,
# dist\FluxaCode-Setup-<version>.exe (scripts/windows_installer.nsi; makensis 3.09: see Installers in docs/development.md).
# Like the release workflow's: from the commit (git archive, uncommitted changes left out), the
# packages of uv.lock, the same Python and the same makensis.
#
# The exe carries no extension: each person installs theirs (Extensions → Install from a .zip, or
# scripts/install_plugin.sh).
set -euo pipefail
cd "$(dirname "$0")/.."

MODE=onefile
case "${1:-}" in
  "") NAME=FluxaCode; TITLE="Fluxa Code"; COMMAND=cfx ;;
  teste) NAME=FluxaCodeTeste; TITLE="Fluxa Code (teste)"; COMMAND=cfx-teste ;;
  instalador) NAME=FluxaCode; TITLE="Fluxa Code"; COMMAND=cfx; MODE=onedir ;;
  *) echo "uso: $0 [teste|instalador]"; exit 1 ;;
esac
if [ "$MODE" = onedir ]; then
  command -v makensis >/dev/null || { echo "makensis não encontrado — é preciso o 3.09 (o apt do Ubuntu 24.04; veja Instaladores em docs/development.pt-BR.md)"; exit 1; }
fi
PYTHON=3.14.10  # the release workflow's (setup-python), to the patch: the same .pyd and DLLs
command -v py.exe >/dev/null || { echo "py.exe não encontrado — instale o Python no Windows."; exit 1; }
found="$(py.exe "-${PYTHON%.*}" -c 'import platform; print(platform.python_version())' 2>/dev/null | tr -d '\r')"
[ "$found" = "$PYTHON" ] || {
  echo "O Python ${PYTHON%.*} do Windows é o ${found:-(nenhum)}; a rotina de publicação usa o $PYTHON."
  echo "Atualize: winget upgrade Python.Python.${PYTHON%.*} (ou o instalador de python.org)."
  exit 1
}
command -v uv >/dev/null || { echo "uv não encontrado — https://docs.astral.sh/uv/"; exit 1; }

# The installer comes from what git has, as GitHub's: a file only this folder has would be
# missing there (the blank window of 27/10).
if [ "$MODE" = onedir ]; then
  [ -z "$(git status --porcelain)" ] \
    || echo "! Mudanças sem commit ficam de fora: o instalador sai do commit $(git rev-parse --short HEAD)."
  src="$(mktemp -d)"
  trap 'rm -rf "$src"' EXIT
  git archive HEAD | tar -x -C "$src"
  cd "$src"
fi

WINUSER="$(cmd.exe /c 'echo %USERNAME%' 2>/dev/null | tr -d '\r\n')"
BUILD_WSL="/mnt/c/Users/$WINUSER/fluxa-code-build"
BUILD_WIN="C:\\Users\\$WINUSER\\fluxa-code-build"

echo "→ Copiando fontes para $BUILD_WIN"
mkdir -p "$BUILD_WSL"
rsync -a --delete \
  --exclude '__pycache__' --exclude '.config.json' \
  backend frontend desktop.py "$BUILD_WSL/"
mkdir -p "$BUILD_WSL/scripts" && cp scripts/pyinstaller_windows.py "$BUILD_WSL/scripts/"
rm -rf "$BUILD_WSL/plugins"  # the extensions bundled before: the editor carries none now
APP_VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' pyproject.toml)"

# The packages are uv.lock's, as the release installs them; a venv made for others (or by another
# Python) is made anew (pip would leave behind what the lock no longer has).
VPY="$BUILD_WSL/.venv-win/Scripts/python.exe"
REQ=requirements-windows.txt
uv export --locked --no-dev --group windows-build --no-emit-project --no-header --quiet -o "$BUILD_WSL/$REQ"
echo "# Python $PYTHON" >> "$BUILD_WSL/$REQ"
if ! cmp -s "$BUILD_WSL/$REQ" "$BUILD_WSL/.venv-win/$REQ"; then
  echo "→ Criando venv do Windows (Python $PYTHON, pacotes do uv.lock)"
  rm -rf "$BUILD_WSL/.venv-win"
  (cd "$BUILD_WSL" && py.exe "-${PYTHON%.*}" -m venv .venv-win)
  "$VPY" -m pip install --quiet --upgrade pip
  "$VPY" -m pip install --quiet -r "$BUILD_WIN\\$REQ"
  cp "$BUILD_WSL/$REQ" "$BUILD_WSL/.venv-win/$REQ"
fi

echo "→ Compilando com PyInstaller"
# the PyInstaller part is scripts/pyinstaller_windows.py, the release workflow's too
ONEDIR=()
[ "$MODE" = onedir ] && ONEDIR=(--onedir)
(cd "$BUILD_WSL" && "$VPY" scripts\\pyinstaller_windows.py --name "$NAME" --title "$TITLE" \
  --command "$COMMAND" --version "$APP_VERSION" "${ONEDIR[@]}")

if [ "$MODE" = onedir ]; then
  VERSION="$APP_VERSION"
  SETUP="$NAME-Setup-$VERSION.exe"
  echo "→ Gerando o instalador (NSIS)"
  mkdir -p "$BUILD_WSL/dist"
  makensis -V2 -DVERSION="$VERSION" -DSRC="$BUILD_WSL/dist-novo/$NAME" \
    -DOUTFILE="$BUILD_WSL/dist/$SETUP" -DICON="$PWD/frontend/assets/icon.ico" \
    scripts/windows_installer.nsi
  rm -rf "$BUILD_WSL/dist-novo"
  echo
  echo "✓ Instalador: $BUILD_WIN\\dist\\$SETUP"
  exit 0
fi

# Swap the new exe in. An open exe can't be overwritten, but Windows lets a running exe
# be renamed: the open window keeps working, the next launch is the new one (and the
# Explorer menu keeps pointing at dist\$NAME.exe). Then the old builds no window has open
# go; an open one can't be removed and goes in a later build.
DIST="$BUILD_WSL/dist"
mkdir -p "$DIST"
[ -f "$DIST/$NAME.exe" ] && mv "$DIST/$NAME.exe" "$DIST/$NAME-antigo-$(date +%s).exe"
mv "$BUILD_WSL/dist-novo/$NAME.exe" "$DIST/$NAME.exe"
rmdir "$BUILD_WSL/dist-novo" 2>/dev/null || true
for old in "$DIST/$NAME"-antigo*.exe; do rm -f "$old" 2>/dev/null || true; done

echo
echo "✓ Executável: $BUILD_WIN\\dist\\$NAME.exe"
