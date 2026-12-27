#!/bin/sh
# The judge for project 7. It exits 0 only if all the expected results occur.
set -u; bad=0; T=$(mktemp -d); mkdir -p out; export BLOOD_NO_VERDICT_CACHE=1
say() { if [ "$1" = 0 ]; then echo "PASS $2"; else echo "FAIL $2"; bad=1; fi; }
blood check >"$T/log" 2>&1; say $? "check"
blood lint 2>&1 | tee "$T/log" | grep -q '^ok: 0 lint findings'; say $? "lint: $(tail -1 "$T/log")"

blood test --engine vm --timeout 60 >"$T/log" 2>&1 && grep -q 'passed=4 failed=0 skipped=0 refused=0' "$T/log"; say $? "4 tests: $(tail -1 "$T/log")"

# One simulated hour, with no cached result. The time from the test tool counts: it is the run of the test (stage
# `test_run` in `blood --self-profile`). The full command also loads and prepares the project, and is only printed.
# Other work on the computer can only make a run slower, so there are 10 runs at most, until one is faster than 1 s.
hour() { blood test --engine vm -k "one hour" --slowest 1 >"$T/log" 2>&1 && grep -q 'executed=1 passed=1' "$T/log"; }
ok=0; best=99999; each=
for i in 1 2 3 4 5 6 7 8 9 10; do
    [ $best -lt 1000 ] && break
    a=$(date +%s%N); hour || ok=1; all=$((($(date +%s%N) - a) / 1000000))
    ms=$(sed -n 's/^ *\([0-9]*\) ms  queue.one hour.*/\1/p' "$T/log"); ms=${ms:-99999}; each="$each $ms/$all"
    [ "$ms" -le "$all" ] || ok=1; [ "$ms" -lt "$best" ] && best=$ms
done
[ $ok = 0 ] && [ "$best" -lt 1000 ]; say $? "one hour: the test ran in $best ms. Each run, test/full command in ms:$each; load average $(cut -d' ' -f1 /proc/loadavg)"

# The tests need only `core`. A copy without the http package is checked in 1 s.
copy() { mkdir "$T/$1" && cp core/*.blood "$T/$1/" && cd "$T/$1" || exit 9; }
seeds() { # seeds NAME: 200 seeds
    copy "$1"; blood test --engine vm --seeds 0:200 -k "$1" >log 2>&1; r=$?
    [ $r = 0 ] && grep -q 'pass cases=200' log; say $? "$1, seeds 0 to 199: $(tail -1 log)"; [ $r = 0 ] || cat log; exit $bad
}
# Read the simulated clock from the outside: change the hour test to compare the clock with 0, and read the failure.
clock() {
    copy clock; sed -i 's/fiber_now() >= HOUR \* SEC/fiber_now() == 0/' queue_tests.blood
    s=$(blood test --engine vm -k "one hour" 2>&1 | sed -n 's/.*assertion_failed: \([0-9]*\)000000000 != 0$/\1/p')
    [ "${s:-0}" -ge 3600 ]; say $? "the hour test simulates ${s:-0} s"; exit $bad
}
# Mutants: put a mistake in the real code. The simulated tests must fail for each one, and must not hang.
mutant() { # mutant NAME SED
    copy "$1"; sed -i "$2" queue.blood
    if cmp -s queue.blood "$OLDPWD/core/queue.blood"; then echo "FAIL mutant $1 did not change the code"; exit 1; fi
    if ! blood check >log 2>&1; then echo "FAIL mutant $1 does not compile"; exit 1; fi
    timeout 100 blood test --engine vm --timeout 60 >log 2>&1; r=$?
    if [ $r != 1 ] || ! grep -q ' failed=[1-9]' log; then echo "FAIL mutant $1 is not caught: exit $r"; exit 1; fi
    echo "PASS mutant $1 is caught by: $(grep -B1 '^  fail' log | sed -n 's/^queue\.\([^:(]*[^:( ]\).*/\1/p' | tr '\n' ';')"
}
all() { # all JOB...: the results of the jobs that run at the same time
    for p in $P; do wait "$p" || bad=1; done; P=; for j in "$@"; do cat "$T/$j.out"; done
}
P=
(seeds "random servers") >"$T/1.out" 2>&1 & P="$P $!"
(seeds "cancel") >"$T/2.out" 2>&1 & P="$P $!"
(mutant limit+1 's/rules\.limit)/rules.limit + 1)/') >"$T/3.out" 2>&1 & P="$P $!"
(mutant one-at-a-time 's/rules\.limit)/1)/') >"$T/4.out" 2>&1 & P="$P $!"
all 1 2 3 4
(mutant no-timeout 's/with_timeout(rules\.timeout) { \(.*\) }$/\1/; /std\.tasks\.Timeout {}/d') >"$T/5.out" 2>&1 & P="$P $!"
(mutant tries+1 's/n >= rules\.tries/n > rules.tries/') >"$T/6.out" 2>&1 & P="$P $!"
(mutant equal-delay 's/wait\.ns \* 2/wait.ns/') >"$T/7.out" 2>&1 & P="$P $!"
(clock) >"$T/0.out" 2>&1 & P="$P $!"
all 0 5 6 7

# The real program, the real network and the real clock.
blood build app.main -o out/queue >"$T/log" 2>&1; say $? "build the program"
python3 judge.py out/queue 4 3 >"$T/8.out" 2>&1 & P="$P $!"
python3 judge.py out/queue 16 6 >"$T/9.out" 2>&1 & P="$P $!"
all 8 9
rm -rf "$T"; exit $bad
