#!/bin/sh
# The judge for project 8. It exits 0 only if all the expected results occur.
set -u; bad=0; T=$(mktemp -d); export PYTHONDONTWRITEBYTECODE=1
PIN=6ff419a8b171d055a9bfc6904605bceb8b7a80ef # jmespath.py 1.1.0
SEED=20260108
say() { if [ "$1" = 0 ]; then echo "PASS $2"; else echo "FAIL $2"; bad=1; fi; }

# The original program and its tests stay in a cache folder. The download can fail, so try it again.
J=${XDG_CACHE_HOME:-$HOME/.cache}/jmespath.py-$PIN
for _ in 1 2 3 4 5 6 7 8; do
    [ -d "$J" ] && break
    rm -rf "$J.new"
    git clone -q https://github.com/jmespath/jmespath.py "$J.new" && git -C "$J.new" checkout -q $PIN && mv "$J.new" "$J"
done
[ "$(git -C "$J" rev-parse HEAD)" = $PIN ] && [ -z "$(git -C "$J" status --porcelain)" ]; say $? "the original is commit $PIN with no change"

blood check >"$T/log" 2>&1; say $? "check"
blood lint >"$T/log" 2>&1; say $? "lint"
mkdir -p out && blood build -o out/jp >"$T/log" 2>&1; say $? "build"

# Mutants: put a mistake in the real code. One of the two judges must find it.
mutant() { # mutant NAME FILE SED
    mkdir "$T/$1" && cp ./*.blood ./*.py "$T/$1/" && cd "$T/$1" || exit 9
    sed -i "$3" "$2"
    if cmp -s "$2" "$OLDPWD/$2"; then echo "FAIL mutant $1 did not change the code"; exit 1; fi
    if ! blood check >log 2>&1 || ! blood build -o jp >log 2>&1; then echo "FAIL mutant $1 does not compile"; exit 1; fi
    python3 compliance.py "$J" ./jp >c.log 2>&1; c=$?
    python3 differential.py "$J" ./jp $SEED >d.log 2>&1; d=$?
    if [ $c = 0 ] && [ $d = 0 ]; then echo "FAIL mutant $1 survived"; exit 1; fi
    echo "PASS mutant $1 is caught: $(tail -1 c.log); $(tail -1 d.log)"
}
( mutant zero-is-false interpreter.blood 's/^        .Int(_) | .Float(_) | .Expref(_) => false,/        .Int(n) => n.is_zero(),\n        .Float(_) | .Expref(_) => false,/' ) >"$T/m1" 2>&1 & p1=$!
( mutant project-every-slice parser.blood 's/if p.nodes\[left\] is .IndexExpr { .. } || /if /' ) >"$T/m2" 2>&1 & p2=$!
( mutant plain-sum functions.blood 's/^    let corrects = true/    let corrects = false/' ) >"$T/m3" 2>&1 & p3=$!

python3 compliance.py "$J" out/jp >"$T/log" 2>&1; r=$?; sed '$d' "$T/log"; say $r "$(tail -1 "$T/log")"
echo "  skipped: the 6 \"bench\" cases have no expected value, and the original tests do not run them"
echo "  not run: test_lexer, test_parser, test_functions, test_search, test_custom_functions (they call Python objects)"
python3 differential.py "$J" out/jp $SEED >"$T/log" 2>&1; r=$?; sed '$d' "$T/log"; say $r "$(tail -1 "$T/log")"

# The command line: the same bytes on stdout, the same exit status and the same class of error as bin/jp.py.
D="$T/doc.json"; printf '{"a": {"b": [1, 1.0, 1e16, null, "\303\251\\n", [], {}]}, "\360\237\230\200": [[{"k": true}]]}' >"$D"
both() { # both ARGUMENT...
    PYTHONPATH=$J python3 "$J/bin/jp.py" "$@" <"$D" >"$T/o1" 2>"$T/e1"; r1=$?
    out/jp "$@" <"$D" >"$T/o2" 2>"$T/e2"; r2=$?
    [ $r1 = $r2 ] && cmp -s "$T/o1" "$T/o2" && [ "$(head -1 "$T/e1" | cut -d: -f1)" = "$(head -1 "$T/e2" | cut -d: -f1)" ]
    say $? "command line, exit $r2: jp $1 ${2:-}"
}
both '@'; both 'a.b[-1]'; both 'a' -f "$D"; both 'missing'
both 'a.'; both 'abs(a)'; both 'abs(`1`, `2`)'; both 'nothing(a)'
for p in $p1 $p2 $p3; do wait $p || bad=1; done; cat "$T"/m1 "$T"/m2 "$T"/m3
rm -rf "$T"; exit $bad
