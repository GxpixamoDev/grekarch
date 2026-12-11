#!/bin/sh
# Update only the current user's GreakArch desktop from the latest stable release.
set -eu

case "$#:${1:-}" in
    0:) mode=--update ;;
    1:--dry-run) mode=--update-preview ;;
    1:--help|1:-h) printf '%s\n' 'Usage: updatedots.sh [--dry-run]'; exit 0 ;;
    *) printf '%s\n' 'Usage: updatedots.sh [--dry-run]' >&2; exit 2 ;;
esac
if [ "$(id -u)" = 0 ]; then
    echo 'Run updatedots.sh as your desktop user.' >&2
    exit 1
fi

config=${XDG_CONFIG_HOME:-"$HOME/.config"}
script=$(realpath -- "$0")
profile=$(dirname -- "$(dirname -- "$script")")
# A linked installation keeps its editable files next to the launcher.
if [ -L "$config/hypr/control" ] && [ "$profile/hypr/control" -ef "$config/hypr/control" ]; then
    config=$profile
fi
export XDG_CONFIG_HOME="$config"

umask 077
installer=$(mktemp)
trap 'rm -f -- "$installer"' EXIT
trap 'exit 1' HUP INT TERM
printf 'Checking the latest GreakArch release for %s…\n' "$config"
curl -qfsSL --proto '=https' --proto-redir '=https' --retry 2 --connect-timeout 15 --max-time 60 \
    https://github.com/GxpixamoDev/grekarch/releases/latest/download/install -o "$installer"
if [ ! -s "$installer" ]; then
    echo 'The release download returned an empty installer.' >&2
    exit 1
fi
sh "$installer" "$mode"
