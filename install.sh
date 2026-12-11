#!/usr/bin/env sh
set -eu
if [ "${1:-}" = --desktop ]; then
    [ "$#" -eq 1 ] || exit 2
    exec "$(dirname -- "$0")/installer/desktop-install"
fi
exec python3 "$(dirname -- "$0")/tools/install.py" "$@"
