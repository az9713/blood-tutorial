#!/bin/sh
# The judge for project 3. It exits 0 only if all the expected results occur.
set -u; bad=0; T=$(mktemp -d)
say() { if [ "$1" = 0 ]; then echo "PASS $2"; else echo "FAIL $2"; bad=1; fi; }
blood check >"$T/log" 2>&1; say $? "check"
blood lint >"$T/log" 2>&1; say $? "lint"
blood test >"$T/log" 2>&1; say $? "10 tests: $(tail -1 "$T/log")"
sh build.sh >"$T/log" 2>&1; say $? "build the hook, the browser module and the page"

# Mutants: put a mistake in the real code. The tests must fail for each one.
mutant() { # mutant NAME FILE SED
    mkdir "$T/$1" && cp -r workspace.blood package.lock core hook web "$T/$1/" && cd "$T/$1" || exit 9
    sed -i "$3" "$2"
    if cmp -s "$2" "$OLDPWD/$2"; then echo "FAIL mutant $1 did not change the code"; exit 1; fi
    if ! blood check >log 2>&1; then echo "FAIL mutant $1 does not compile"; exit 1; fi
    if blood test >log 2>&1; then echo "FAIL mutant $1 survived"; exit 1; fi
    echo "PASS mutant $1 is caught by: $(grep -B1 '^  fail' log | grep -oE '^(gate|hook)\.[^(]*' | head -2 | tr '\n' ';')"
}
( mutant reusable-approval core/gate.blood 's/^        s.approval = .None$//' ) >"$T/m1" 2>&1 & p1=$!
( mutant approve-latest core/gate.blood 's/s.pending is .Some(now) \&\& now == read/s.pending is .Some(_)/' ) >"$T/m2" 2>&1 & p2=$!
( mutant ignore-save-error hook/main.blood 's/^    save(path, s)?$/    let _ = try save(path, s)/' ) >"$T/m3" 2>&1 & p3=$!
for p in $p1 $p2 $p3; do wait $p || bad=1; done; cat "$T"/m1 "$T"/m2 "$T"/m3

# The real program with the real hook input.
export GATE_FILE="$T/gate.json"; H=$PWD/out/gate-hook
call() { printf '{"session_id":"x","hook_event_name":"PreToolUse","tool_name":"Bash","tool_input":{"command":"%s"}}' "$1" | "$H"; }
[ -z "$(call 'ls')" ]; say $? "ls passes with no answer"
call "git push" | grep -q '"permissionDecision":"deny"'; say $? "git push is denied"
echo yes | "$H" review | grep -q "Approved for one run"; say $? "a person approves"
call "git push --force" | grep -q '"deny"'; say $? "git push --force is denied"
call "git push" | grep -q '"allow"'; say $? "git push is allowed one time"
call "git push" | grep -q '"deny"'; say $? "the second git push is denied"
# 20 calls at the same time and one approval: exactly one call can run.
echo yes | "$H" review >/dev/null
for i in $(seq 20); do call "git push" >"$T/r$i" & done; wait
n=$(cat "$T"/r[0-9]* | grep -c '"allow"'); [ "$n" = 1 ]; say $? "20 calls at the same time: $n allowed"
echo '{' >"$GATE_FILE"; call "git push" | grep -q '"deny"'; say $? "a damaged file denies the command"

# The browser module gives the same answers as the tests.
node -e '
const b=require("fs").readFileSync("out/gate.wasm");
WebAssembly.instantiate(b,{}).then(({instance:{exports:x}})=>{x.__wasm_call_ctors?.();const p=x.blood_alloc(64,16)>>>0;
const r=[0,1,2,4].map(d=>x.gate_attack(p,64,d)+"/"+x.gate_states(d)).join(" ");console.log(r);
process.exit(r.replace(/\/\d+/g,"")==="0 5 4 5"?0:1)})' >"$T/log" 2>&1; say $? "browser module: attack steps/states for designs 0 1 2 4: $(cat "$T/log")"
rm -rf "$T"; exit $bad
