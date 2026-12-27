#!/bin/sh
# Build the native hook, the browser module and the one-file page. The results go to out/.
set -eu
mkdir -p out
blood build hook.main -o out/gate-hook
blood build web --cdylib --target wasm32-unknown-unknown -o out/gate.wasm
python3 - <<'P'
import base64
page = open("web/page.html", encoding="utf8").read()
open("out/gate.html", "w", encoding="utf8").write(page.replace("@WASM@", base64.b64encode(open("out/gate.wasm", "rb").read()).decode()))
P
ls -l out
