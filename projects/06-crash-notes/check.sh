#!/bin/sh
# The judge for project 6. It exits 0 only if all the expected results occur.
set -u; bad=0; T=$(mktemp -d)
export BLOOD_NO_VERDICT_CACHE=1 # run the crashes each time; do not reuse a stored result
say() { if [ "$1" = 0 ]; then echo "PASS $2"; else echo "FAIL $2"; bad=1; fi; }
blood check >"$T/log" 2>&1; say $? "check"
blood lint >"$T/log" 2>&1 && grep -q "^ok: 0 lint findings" "$T/log"; say $? "lint has no finding"
blood test --show-output >"$T/log" 2>&1; say $? "4 tests: $(tail -1 "$T/log")"
n=$(sed -n 's/.*Counts { crashes: \([0-9]*\).*/\1/p' "$T/log")
[ "${n:-0}" -ge 1000 ]; say $? "simulated crashes, seeds 0 to 999: $(sed -n 's/.*Counts { \(.*\) }.*/\1/p' "$T/log")"
blood build -o "$T/notes" >"$T/log" 2>&1; say $? "build"

# Mutants: put a mistake in the real code. The tests must fail for each one.
mutant() { # mutant NAME SED
    mkdir "$T/$1" && cp package.blood main.blood notes_tests.blood "$T/$1/" && cd "$T/$1" || exit 9
    sed -i "$2" main.blood
    if cmp -s main.blood "$OLDPWD/main.blood"; then echo "FAIL mutant $1 did not change the code"; exit 1; fi
    if ! blood check >log 2>&1; then echo "FAIL mutant $1 does not compile"; exit 1; fi
    if blood test >log 2>&1; then echo "FAIL mutant $1 survived"; exit 1; fi
    if ! grep -q '^  fail' log; then echo "FAIL mutant $1: no test ran"; exit 1; fi
    echo "PASS mutant $1 is caught by: $(grep -B1 '^  fail' log | grep -oE '^notes\.[^(]*' | tr '\n' ';')"
}
( mutant no-file-sync '/^    std.sys.Fs.sync(fd, .Stable)?$/d' ) >"$T/m1" 2>&1 & p1=$!
( mutant no-directory-sync '/^    std.sys.Fs.sync(dir, .Stable)?$/d' ) >"$T/m2" 2>&1 & p2=$!
( mutant ignore-sync-error 's/^    std.sys.Fs.sync(fd, .Stable)?$/    let _ = try std.sys.Fs.sync(fd, .Stable)/' ) >"$T/m3" 2>&1 & p3=$!
for p in $p1 $p2 $p3; do wait "$p" || bad=1; done
( mutant directory-sync-only-for-a-new-file 's/^    std.sys.Fs.sync(dir, .Stable)?$/    if log.is_empty() { std.sys.Fs.sync(dir, .Stable)? }/' ) >"$T/m4" 2>&1 & p1=$!
( mutant keep-the-torn-tail '/^    if end < log.len()/d' ) >"$T/m5" 2>&1 & p2=$!
( mutant no-new-copy-after-an-error '/^    errdefer /d' ) >"$T/m6" 2>&1 & p3=$!
for p in $p1 $p2 $p3; do wait "$p" || bad=1; done
cat "$T"/m[1-6]

# The real program on the real disk.
export NOTES_FILE="$T/notes.log"; N=$T/notes
same() { [ "$("$N" list)" = "$(printf "$1")" ]; }
[ "$("$N" add one)" = saved ] && [ "$("$N" add two)" = saved ] && same 'one\ntwo'; say $? "add two notes and list them"
truncate -s -2 "$NOTES_FILE"; same 'one'; say $? "after a cut in the last record, the first note is still there"
[ "$("$N" add three)" = saved ] && [ "$("$N" add four)" = saved ] && same 'one\nthree\nfour'; say $? "new notes after the cut are readable"
NOTES_FILE=$T/no-folder/x "$N" add one >"$T/log" 2>/dev/null; [ $? = 1 ] && [ ! -s "$T/log" ]; say $? "a disk error exits 1 and does not print saved"
# Each add wants to repair the cut file. Without the lock, a repair removes a note of another add.
rm "$NOTES_FILE"
for r in 1 2 3 4 5; do
    "$N" add "cut $r" >/dev/null; truncate -s -2 "$NOTES_FILE"
    for i in 1 2 3 4 5 6 7 8 9 10; do "$N" add "note $r $i" >"$T/r$r-$i" & done; wait
done
[ "$(cat "$T"/r[0-9]* | grep -c '^saved$')" = 50 ] && [ "$("$N" list | sort -u | wc -l)" = 50 ]; say $? "5 times 10 adds at the same time on a cut file: all 50 saved and listed"

# kill -9 tests the program, not the disk: the Linux page cache survives it. It is no power failure.
python3 - "$N" "$T/kill.log" <<'P'
import os, random, subprocess, sys, time
os.environ["NOTES_FILE"] = sys.argv[2]
add = lambda i: subprocess.Popen([sys.argv[1], "add", f"note {i}"], stdout=subprocess.PIPE)
random.seed(6); start = time.time()
for i in range(20): add(i).communicate()
usual = (time.time() - start) / 20
saved, killed = list(range(20)), 0
for i in range(20, 420):
    p = add(i)
    if i % 2: time.sleep(random.uniform(0, usual)); p.kill() # the next add always runs to its end
    if b"saved" in p.communicate()[0]: saved.append(i)
    killed += p.returncode == -9
got = [int(x.split()[1]) for x in subprocess.check_output([sys.argv[1], "list"], text=True).splitlines()]
ok = [i for i in got if i in set(saved)] == saved and got == sorted(set(got)) and killed > 20 and len(saved) >= 220
print("PASS" if ok else "FAIL", f"a loop of 400 adds, kill -9 at a random time in each second one: {killed} killed, {len(saved)} saved, all in the list; {len(got) - len(saved)} not confirmed but in the list")
sys.exit(not ok)
P
[ $? = 0 ] || bad=1
rm -rf "$T"; exit $bad
