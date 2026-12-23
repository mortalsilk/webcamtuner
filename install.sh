#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
if [[ $EUID -eq 0 ]]; then echo "Run this installer as your desktop user." >&2; exit 1; fi
extra='[preview]'
case "${1:-}" in
  --no-preview) extra='' ;;
  '') ;;
  *) echo 'Usage: ./install.sh [--no-preview]' >&2; exit 2 ;;
esac
missing=()
if ! /usr/bin/python3 -c "import venv, ensurepip" 2>/dev/null; then missing+=(python3-venv); fi
for pkg in python3 v4l-utils libxcb-cursor0 libxcb-xinerama0 libxcb-icccm4 libxcb-keysyms1 libxcb-image0 libxcb-render-util0 libxcb-xkb1 libxkbcommon-x11-0 libgl1 libegl1 libdbus-1-3 libfontconfig1 libwayland-client0; do
  if ! dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null | grep -q 'install ok installed'; then missing+=("$pkg"); fi
done
if (( ${#missing[@]} )); then
  sudo apt-get update
  sudo apt-get install -y "${missing[@]}"
fi
data="${XDG_DATA_HOME:-$HOME/.local/share}"
dest="$data/webcamtuner"
bin="$HOME/.local/bin"
icons="$data/icons/hicolor/scalable/apps"
mkdir -p "$bin" "$dest" "$data/applications" "$icons"
if [[ -e "$bin/webcamtuner" && "$(readlink "$bin/webcamtuner" || true)" != "$dest/venv/bin/webcamtuner" ]]; then
  echo "Existing unrelated command at $bin/webcamtuner. Move it before installing." >&2
  exit 1
fi
/usr/bin/python3 -m venv "$dest/venv"
stage="$(mktemp -d)"
trap 'rm -rf -- "$stage"' EXIT
cp -R webcamtuner pyproject.toml LICENSE README.md "$stage/"
"$dest/venv/bin/python" -m pip install --upgrade "$stage$extra"
ln -sfn "$dest/venv/bin/webcamtuner" "$bin/webcamtuner"
install -m 644 webcamtuner/resources/icons/webcamtuner.svg "$icons/webcamtuner.svg"
/usr/bin/python3 - "$bin/webcamtuner" "$data/applications/webcamtuner.desktop" <<'PY'
from pathlib import Path
import sys
exe=sys.argv[1].replace('%','%%')
for ch in ('\\','"','`','$'):
    exe=exe.replace(ch,'\\'+ch)
Path(sys.argv[2]).write_text(Path("webcamtuner.desktop").read_text().replace("Exec=webcamtuner",f'Exec="{exe}"'))
PY
echo "Installed webcamtuner. Open it from your application menu or run $bin/webcamtuner"
case ":$PATH:" in *":$bin:"*) ;; *) echo 'Add $HOME/.local/bin to PATH or sign out and back in to enable the short command.' ;; esac
