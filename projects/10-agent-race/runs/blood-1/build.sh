#!/bin/sh
# Builds ./ledger for Linux x86-64. Needs Blood 0.0.25 and Clang 16 or later; no network.
set -eu
cd "$(dirname "$0")"
if ! command -v blood >/dev/null 2>&1 && [ -r "$HOME/blood-tools/env.sh" ]; then
    LD_LIBRARY_PATH=${LD_LIBRARY_PATH:-}
    . "$HOME/blood-tools/env.sh"
fi
blood build ledger.main -o ./ledger
