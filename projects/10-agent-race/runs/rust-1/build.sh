#!/bin/sh
set -e
cd "$(dirname "$0")"
rustc --edition 2024 -C opt-level=3 -C strip=symbols --crate-name ledger -o ledger main.rs
