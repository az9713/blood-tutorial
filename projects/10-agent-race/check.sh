#!/bin/sh
# The judge of the judge: the hidden tests must accept a correct program and refuse each planted mistake.
# Then the saved programs of the race are built and tested again. Without the compiler, that check fails.
set -u; bad=0; T=$(mktemp -d)
python3 hidden_tests.py python3 "$PWD/reference.py" >"$T/ref" 2>&1; r=$?
sed -n '/^FAIL/p' "$T/ref"; [ $r = 0 ] && echo "PASS the correct program: $(tail -1 "$T/ref")" || { echo "FAIL the correct program: $(tail -1 "$T/ref")"; bad=1; }
mutant() { # mutant NAME SED TEST-THAT-MUST-FAIL
    sed "$2" reference.py >"$T/$1.py"
    if cmp -s reference.py "$T/$1.py"; then echo "FAIL mistake $1 did not change the program"; return 1; fi
    ONLY=$3 python3 hidden_tests.py python3 "$T/$1.py" >"$T/$1" 2>&1
    if grep -qE "^FAIL $3 [|] (AssertionError|JSONDecodeError)" "$T/$1"; then echo "PASS mistake $1 is found by the test '$3'"; else echo "FAIL mistake $1 is not found by '$3'"; cat "$T/$1"; return 1; fi
}
mutant no-lock '/fcntl.flock/d' 'adds at the same time' >"$T/a" & a=$!
mutant write-in-place 's/path + ".tmp", "w"/path, "w"/; /os.replace/d' 'killed at any moment' >"$T/b" & b=$!
mutant reuse-ids 's/d\["entries"\] = keep/&; d["next_id"] = max([e["id"] for e in keep], default=0) + 1/' 'remove keeps ids unique' >"$T/c" & c=$!
wait $a || bad=1; wait $b || bad=1; wait $c || bad=1
mutant float-sum 's/str(sum(\(.*\))) *\]$/str(int(float(sum(\1)))) ]/; s/return \[str(sum(e\["cents"\] for e in load(path)\["entries"\]))\]/return [str(int(float(sum(e["cents"] for e in load(path)["entries"]))))]/' 'sum limit' >"$T/d" & a=$!
mutant tag-order 's/(-x\[1\]\[0\], x\[0\])/-x[1][0]/' 'report order' >"$T/e" & b=$!
mutant wrong-status 's/raise Stop(3, "the file is not JSON")/raise Stop(2, "x")/' 'not json' >"$T/f" & c=$!
wait $a || bad=1; wait $b || bad=1; wait $c || bad=1
cat "$T"/[a-f]
export PATH="$HOME/race-tools/rust/bin:$HOME/race-tools/go/bin:$PATH"
for n in blood-1 rust-1 go-1; do
    cp -r "runs/$n" "$T/$n-p"
    ( cd "$T/$n-p" && sh build.sh ) >"$T/log" 2>&1 && python3 hidden_tests.py "$T/$n-p/ledger" >"$T/log" 2>&1; r=$?
    if [ $r = 0 ]; then echo "PASS the saved program $n: $(tail -1 "$T/log")"; else echo "FAIL the saved program $n"; tail -5 "$T/log"; bad=1; fi
done
( cd "$T/blood-1-p" && blood check && blood lint ) >"$T/log" 2>&1 && echo "PASS blood check and blood lint of blood-1" || { echo "FAIL blood check or blood lint of blood-1"; cat "$T/log"; bad=1; }
rm -rf "$T"; exit $bad
