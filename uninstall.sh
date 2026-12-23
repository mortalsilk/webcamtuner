#!/usr/bin/env bash
set -euo pipefail
if [[ $EUID -eq 0 ]]; then echo "Run as your desktop user." >&2; exit 1; fi
data="${XDG_DATA_HOME:-$HOME/.local/share}"
config="${XDG_CONFIG_HOME:-$HOME/.config}"
bin="$HOME/.local/bin/webcamtuner"
if [[ "$(readlink "$bin" || true)" == "$data/webcamtuner/venv/bin/webcamtuner" ]]; then rm -- "$bin"; fi
rm -f -- "$data/applications/webcamtuner.desktop" "$data/icons/hicolor/scalable/apps/webcamtuner.svg" "$config/autostart/webcamtuner.desktop"
rm -rf -- "$data/webcamtuner/venv"
echo "Removed webcamtuner. Your settings and profiles have been preserved."
