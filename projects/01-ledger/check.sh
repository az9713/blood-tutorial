#!/bin/sh
# The judge for project 1. It exits 0 only if all the expected results occur.
set -u; bad=0
want() { # want LABEL EXPECTED_EXIT EXPECTED_TEXT COMMAND...
    label=$1 code=$2 text=$3; shift 3
    out=$("$@" 2>&1); got=$?
    if [ $got -eq "$code" ] && printf '%s' "$out" | grep -qF -- "$text"; then echo "PASS $label"
    else echo "FAIL $label (exit $got)"; printf '%s\n' "$out" | tail -15; bad=1; fi
}
want "check accepts the ledger" 0 "ok: check" blood check
want "lint has no finding" 0 "" blood lint
want "5 tests pass" 0 "failed=0" blood test
want "build makes a program" 0 "ok: built" blood build -o /tmp/ledger-demo
export LEDGER_FILE=/tmp/ledger-demo.json; rm -f "$LEDGER_FILE"
want "add 1250 food" 0 "total: 1250 cents" /tmp/ledger-demo add 1250 food
want "add 300 bus" 0 "total: 1550 cents" /tmp/ledger-demo add 300 bus
want "total food" 0 "total: 1250 cents" /tmp/ledger-demo total food
want "split 100 for 3" 0 "[34, 33, 33]" /tmp/ledger-demo split 100 3
want "a bad amount exits 2" 2 "bad amount: 12.50" /tmp/ledger-demo add 12.50 food
echo '{"entries":[{' > "$LEDGER_FILE"
want "a damaged file exits 2" 2 "not a ledger file" /tmp/ledger-demo total
cd planted
want "check accepts the planted bug" 0 "ok: check" blood check
want "the property test finds the planted bug" 1 "assertion_failed" blood test
rm -f /tmp/ledger-demo /tmp/ledger-demo.json
exit $bad
