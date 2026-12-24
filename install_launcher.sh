#!/usr/bin/env bash
# Put "AZURE2 Plotter" in the desktop application menu (a freedesktop .desktop entry).
#   ./install_launcher.sh              install or update
#   ./install_launcher.sh --uninstall  remove it
set -eu
HERE="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")" && pwd)"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
F="$APPS/azure2-plotter.desktop"

if [ "${1:-}" = "--uninstall" ]; then
  rm -f "$F"
  command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
  echo "Removed $F"
  exit 0
fi

chmod +x "$HERE/start.sh"
mkdir -p "$APPS"
cat >"$F" <<DESKTOP
[Desktop Entry]
Type=Application
Version=1.5
Name=AZURE2 Plotter
GenericName=R-matrix fit plotter
Comment=Plot AZURE2 fits, read chi-squared and level tables, make LaTeX tables
Exec="$HERE/start.sh"
Icon=$HERE/web/public/icon.svg
Terminal=false
StartupNotify=false
Categories=Science;Physics;
Keywords=AZURE2;R-matrix;nuclear;plot;chi2;
Actions=stop;restart;

[Desktop Action stop]
Name=Stop server
Exec="$HERE/start.sh" stop

[Desktop Action restart]
Name=Restart server
Exec="$HERE/start.sh" restart
DESKTOP
chmod +x "$F"
command -v desktop-file-validate >/dev/null && desktop-file-validate "$F"
command -v update-desktop-database >/dev/null && update-desktop-database "$APPS" 2>/dev/null || true
echo "Installed $F"
echo "Find \"AZURE2 Plotter\" in the application menu (Super key, then type azure)."
