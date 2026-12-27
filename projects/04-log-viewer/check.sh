#!/bin/sh
# The judge for project 4. It exits 0 only if all the expected results occur.
set -u; bad=0; T=$(mktemp -d); export PYTHONDONTWRITEBYTECODE=1
SEED=20261227; echo "seed $SEED; $(grep --version | head -1), locale C.utf8; $(tmux -V), 80 x 24 cells"
say() { if [ "$1" = 0 ]; then echo "PASS $2"; else echo "FAIL $2"; bad=1; fi; }
blood check >"$T/log" 2>&1; say $? "check"
blood lint >"$T/log" 2>&1; say $? "lint"
mkdir -p out && blood build -o out/logview >"$T/log" 2>&1; say $? "build"
out/logview "$T/missing" 2>"$T/log"; [ $? = 1 ] && grep -q "cannot read" "$T/log"; say $? "a missing file gives a message and exit status 1"

# Mutants: put a mistake in the real code. One folder for all, because a second build there takes about 1 s and not 8 s.
mkdir "$T/m" && cp package.blood package.lock "$T/m/"
mutant() { # mutant NAME SED
    sed "$2" main.blood >"$T/m/main.blood"
    if cmp -s main.blood "$T/m/main.blood"; then echo "FAIL mutant $1 did not change the code"; bad=1; return; fi
    if ! ( cd "$T/m" && blood check && blood build --dev -o "$T/mutant-$1" ) >"$T/log" 2>&1; then echo "FAIL mutant $1 does not compile"; bad=1; fi
}
mutant backspace-keeps-old-lines '/floor_char_boundary/{n;d}'
mutant last-line-lost 's/if regex.is_match_bytes(/if end < s.data.len() \&\& regex.is_match_bytes(/'
mutant last-page-off-by-one 's/{ count - s.page }/{ count - s.page - 1 }/'
mutant error-clears-lines 's/{ s.error = why.clone() }/{\n            s.error = why.clone()\n            s.hits.clear()\n        }/'
mutant raw-control-characters 's/terminal.sanitize_visible(\(.*\)), width/\1, width/'
caught() { # The judge must find each mutant on the screen.
    for m in "$@"; do
        if python3 judge.py "$T/mutant-$m" $SEED screen >"$T/$m.log" 2>&1; then echo "FAIL mutant $m survived"
        elif ! grep -q '^FAIL' "$T/$m.log"; then echo "FAIL mutant $m: the judge did not run: $(tail -1 "$T/$m.log")"
        else echo "PASS mutant $m is caught: $(grep -m1 '^FAIL' "$T/$m.log" | cut -c6-230)"; fi
    done
}
caught backspace-keeps-old-lines last-line-lost >"$T/c1" & p1=$!
caught last-page-off-by-one error-clears-lines >"$T/c2" & p2=$!
caught raw-control-characters >"$T/c3" & p3=$!
python3 judge.py out/logview $SEED screen || bad=1
wait $p1 $p2 $p3; cat "$T"/c[123]; if grep -q '^FAIL' "$T"/c[123]; then bad=1; fi
# The times come last, when no other part runs.
python3 judge.py out/logview $SEED big || bad=1
rm -rf "$T"; exit $bad
