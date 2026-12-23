#!/bin/sh
# Fluxa Code on Linux, for the current user, without sudo:
#
#   curl -fsSL https://github.com/PerfecSys/fluxa-code/releases/latest/download/install.sh | sh
#   sh install.sh fluxa-code-linux.tar.gz    from a package already downloaded (offline)
#   sh install.sh --uninstall                 your settings (~/.config/FluxaCode) stay
#
# The editor goes to ~/.local/share/fluxa-code — each version in a folder of its own and
# `current` pointing at it, so a failed update leaves the one before as it was. Its Python
# and packages are set up by uv (installed too when missing: it brings its own Python,
# whatever the distribution has). `cfx` goes to ~/.local/bin and the editor into the
# applications menu. Running it again updates. The window is Chrome, Chromium or Edge in
# app mode; without them, a tab of the default browser (the editor ends when it closes).
#
# The package comes from the latest release of CE_REPO, or from CE_PACKAGE_URL.
set -eu

REPO="${CE_REPO:-PerfecSys/fluxa-code}"
PACKAGE_URL="${CE_PACKAGE_URL:-https://github.com/$REPO/releases/latest/download/fluxa-code-linux.tar.gz}"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APP="$DATA/fluxa-code"
BIN="$HOME/.local/bin"
MENU="$DATA/applications/fluxa-code.desktop"
LINK="$DATA/applications/fluxa-code-link.desktop"  # opens fluxa-code://… (backend/company.py)

case "${LC_ALL:-${LANG:-}}" in pt*) PT=1 ;; *) PT= ;; esac
say() { if [ -n "$PT" ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }
fail() { say "$1" "$2" >&2; exit 1; }

fetch() {  # url → stdout
  if command -v curl >/dev/null 2>&1; then curl -fsSL "$1"
  elif command -v wget >/dev/null 2>&1; then wget -qO- "$1"
  else fail "Preciso do curl ou do wget para baixar." "curl or wget is needed to download."
  fi
}

# An open editor: its files can't be swapped or removed under it.
running() {
  command -v pgrep >/dev/null 2>&1 && pgrep -f "$APP/.*desktop\.py" >/dev/null 2>&1
}

uninstall() {
  ! running || fail "Feche o Fluxa Code antes de desinstalar." "Close Fluxa Code before uninstalling."
  rm -rf "$APP" "$BIN/cfx" "$MENU" "$LINK"
  refresh_menu
  say "Fluxa Code removido. As suas configurações ficaram em ~/.config/FluxaCode." \
      "Fluxa Code removed. Your settings stay in ~/.config/FluxaCode."
}

find_uv() {
  if command -v uv >/dev/null 2>&1; then
    command -v uv
  elif [ -x "$BIN/uv" ]; then
    printf '%s\n' "$BIN/uv"
  else
    say "→ Instalando o uv, que cuida do Python do editor" "→ Installing uv, which takes care of the editor's Python" >&2
    fetch https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$BIN" UV_NO_MODIFY_PATH=1 sh >/dev/null 2>&1 || true
    [ -x "$BIN/uv" ] || fail "Não consegui instalar o uv: veja https://docs.astral.sh/uv/" \
                             "Couldn't install uv: see https://docs.astral.sh/uv/"
    printf '%s\n' "$BIN/uv"
  fi
}

refresh_menu() {
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$(dirname "$MENU")" 2>/dev/null || true
  fi
}

install_launchers() {
  mkdir -p "$BIN" "$(dirname "$MENU")"
  missing="$(say 'nenhum arquivo ou pasta com esse nome' 'no such file or folder')"
  cat > "$BIN/cfx" <<EOF
#!/bin/sh
# Fluxa Code: cfx . — written by its install.sh
case "\${1:-}" in fluxa-code:*) link=1; set -- "\$1" ;; *) link= ;; esac  # a click in the browser: the link alone
if [ \$# -gt 0 ] && [ -z "\$link" ]; then
  [ -e "\$1" ] || { printf '%s\n' "cfx: \$1: $missing" >&2; exit 1; }
  case "\$1" in -*) set -- "./\$1" ;; esac
  set -- "\$(realpath "\$1")"
fi
# what goes wrong opening it lands in desktop.log, beside the config (as on Windows)
log="\${XDG_CONFIG_HOME:-\$HOME/.config}/FluxaCode"
mkdir -p "\$log"
nohup "$APP/current/.venv/bin/python" "$APP/current/desktop.py" "\$@" >>"\$log/desktop.log" 2>&1 &
EOF
  chmod +x "$BIN/cfx"

  cat > "$MENU" <<EOF
[Desktop Entry]
Type=Application
Name=Fluxa Code
Comment=$(say 'Editor de código com terminal, Git, bancos de dados e IA' 'Code editor with terminal, Git, databases and AI')
Exec="$BIN/cfx" %f
Icon=$APP/current/frontend/assets/icon.svg
Terminal=false
Categories=Development;TextEditor;IDE;
EOF
  cat > "$LINK" <<EOF
[Desktop Entry]
Type=Application
Name=Fluxa Code
Exec="$BIN/cfx" %u
Icon=$APP/current/frontend/assets/icon.svg
Terminal=false
NoDisplay=true
MimeType=x-scheme-handler/fluxa-code;
EOF
  refresh_menu
}

main() {
  if [ "${1:-}" = "--uninstall" ]; then
    uninstall
    return
  fi
  ! running || fail "Feche o Fluxa Code antes de atualizar." "Close Fluxa Code before updating."

  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  if [ $# -gt 0 ]; then
    [ -f "$1" ] || fail "Não achei o pacote: $1" "Package not found: $1"
    tar -xzf "$1" -C "$tmp"
  else
    say "→ Baixando o Fluxa Code" "→ Downloading Fluxa Code"
    fetch "$PACKAGE_URL" | tar -xz -C "$tmp"
  fi
  [ -f "$tmp/fluxa-code/desktop.py" ] || fail "Este não é um pacote do Fluxa Code." "Not a Fluxa Code package."
  uv="$(find_uv)"

  version="$(sed -n 's/^version = "\(.*\)"/\1/p' "$tmp/fluxa-code/pyproject.toml")"
  mkdir -p "$APP"
  dir="$(mktemp -d "$APP/$version.XXXXXX")"
  rmdir "$dir"
  mv "$tmp/fluxa-code" "$dir"
  say "→ Instalando o Python e os pacotes do editor" "→ Installing the editor's Python and packages"
  # the Python the tests run on: a newer one may lack ready packages (and need a C compiler)
  if ! UV_PROJECT_ENVIRONMENT="$dir/.venv" "$uv" sync --quiet --frozen --no-dev --python 3.12 --project "$dir"; then
    rm -rf "$dir"
    fail "A instalação dos pacotes falhou; a versão anterior continua." \
         "Installing the packages failed; the previous version stays."
  fi
  ln -sfn "$dir" "$APP/current"
  for old in "$APP"/*; do  # the versions before (`current` is a link: never followed)
    [ -L "$old" ] || [ "$old" = "$dir" ] || rm -rf "$old"
  done
  install_launchers

  say "✓ Fluxa Code $version instalado. Abra pelo menu de aplicativos ou com: cfx ." \
      "✓ Fluxa Code $version installed. Open it from the applications menu or with: cfx ."
  case ":$PATH:" in
    *":$BIN:"*) ;;
    *) say "  O $BIN não está no PATH: abra uma sessão nova ou ponha no ~/.profile: export PATH=\"\$HOME/.local/bin:\$PATH\"" \
           "  $BIN isn't on PATH: log in again or add to ~/.profile: export PATH=\"\$HOME/.local/bin:\$PATH\"" ;;
  esac
  browser=
  for name in chromium chromium-browser google-chrome microsoft-edge; do
    if command -v "$name" >/dev/null 2>&1; then browser=1; fi
  done
  [ -n "$browser" ] || say "  Sem Chrome, Chromium ou Edge, o editor abre no navegador padrão. Para ter uma janela própria, instale um deles." \
                           "  Without Chrome, Chromium or Edge, the editor opens in the default browser. For a window of its own, install one of them."
  say "  Para desinstalar: sh $APP/current/install.sh --uninstall" "  To uninstall: sh $APP/current/install.sh --uninstall"
}

# Last line: a download cut short runs nothing.
main "$@"
