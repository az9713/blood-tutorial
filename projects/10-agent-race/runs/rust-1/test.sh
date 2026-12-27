#!/bin/bash
# Tests ./ledger in a new folder below /tmp. Use: sh build.sh && bash test.sh
# With an argument (rules, parallel or kill) it runs only that part.
if [ $# = 0 ]; then
  pids=; status=0
  for part in rules parallel kill; do bash "$0" $part & pids="$pids $!"; done
  for p in $pids; do wait "$p" || status=1; done
  exit $status
fi
here=$(cd "$(dirname "$0")" && pwd)
dir=$(mktemp -d /tmp/ledger-test.XXXXXX)
trap 'chmod -R u+w "$dir"; rm -rf "$dir"' EXIT
cp "$here/ledger" "$dir/ledger"; cd "$dir" || exit 1
unset LEDGER_FILE
L=$dir/ledger; mkdir w; cd w || exit 1
fails=0; count=0
bad() { fails=$((fails+1)); echo "FAIL: $*"; }
# t STATUS OUTPUT ARGS...: also checks stderr, and that errors and reads change nothing
t() {
  local want=$1 out=$2 f=${LEDGER_FILE-ledger.json} before got exp; shift 2; count=$((count+1))
  before=$(cat "$f" 2>&1 | cksum)
  got=$("$L" "$@" 2>"$dir/err"; echo "s$?")
  exp="${out:+$out$'\n'}s$want"
  [ "$got" = "$exp" ] || bad "[$*] want <$exp> got <$got>"
  if [ "$want" = 0 ]; then [ -s "$dir/err" ] && bad "[$*] stderr"
  else grep -q '^error: ' "$dir/err" || bad "[$*] no error text"; fi
  case "$want$1" in 0add|0remove) ;; *) [ "$before" = "$(cat "$f" 2>&1 | cksum)" ] || bad "[$*] changed file";; esac
}
v() { printf "$2" > ledger.json; t "$1" "$3" list; }   # v STATUS JSON OUTPUT
M=9223372036854775807; I=9007199254740991; T32=abcdefghijklmnopqrstuvwxyz012345

if [ "$1" = rules ]; then
# arguments
"$L" 2>/dev/null; [ $? = 2 ] || bad "no command"
t 2 "" ""; t 2 "" foo; t 2 "" list x; t 2 "" report x; t 2 "" total a b; t 2 "" add 1; t 2 "" add 1 a b
t 2 "" remove; t 2 "" remove 1 2; t 2 "" split 1; t 2 "" split 1 2 3; t 2 "" --help
for n in 0 -1 +1 01 1.0 1e3 "" " 1" "1 " 1000000000000000001 99999999999999999999999 １ x; do
  t 2 "" add "$n" a; t 2 "" remove "$n"; t 2 "" split "$n" 2; t 2 "" split 2 "$n"
done
t 2 "" split 1 1001; t 2 "" remove 9007199254740992
for g in "" A a_b "a b" é "${T32}6" $'a\n' $'\377'; do t 2 "" add 1 "$g"; t 2 "" total "$g"; done
# basic use
t 0 "" list; t 0 0 total; t 0 "" report; t 0 0 total x
[ -z "$(ls -A)" ] || bad "a read made a file"
t 2 "" remove 1
t 0 "added 1" add 1250 food; t 0 "added 2" add 300 bus; t 0 1550 total; t 0 300 total bus; t 0 0 total zzz
t 0 "removed 2" remove 2; t 2 "" remove 2; t 0 "added 3" add 1000000000000000000 $T32
t 0 "1 1250 food"$'\n'"3 1000000000000000000 $T32" list
rm ledger.json
for a in "5 b" "5 a-" "5 a" "2 c" "7 c" "5 a0"; do "$L" add $a >/dev/null; done
t 0 $'c 9 2\na 5 1\na- 5 1\na0 5 1\nb 5 1' report
t 0 "4 3 3" split 10 3; t 0 "1 1 0 0" split 2 4; t 0 1000000000000000000 split 1000000000000000000 1
[ "$("$L" split 1000000000000000000 999 | tr ' ' '+' | bc | tr -d '\\\n')" = 1000000000000000000 ] || bad "split sum"
# validity
v 0 ' \t\r\n{ "entries" :[ {"tag":"a","id":1 ,"cents":5}\n], "next_id":2}\n ' "1 5 a"
v 0 '{"n\\u0065xt_id":2,"entries":[{"id":1,"cents":5,"tag":"\\u0061\\u002D"}]}' "1 5 a-"
v 0 "{\"next_id\":$I,\"entries\":[]}" ""; t 2 "" add 1 a
v 0 "{\"next_id\":$((I-1)),\"entries\":[]}" ""; t 0 "added $((I-1))" add 1 a; t 2 "" add 1 a; t 0 "$((I-1)) 1 a" list
E='{"id":1,"cents":5,"tag":"a"}'
for j in '' ' ' '{}' '[]' null '{"next_id":1}' '{"entries":[]}' '{"next_id":0,"entries":[]}' '{"next_id":-0,"entries":[]}' \
  '{"next_id":1.0,"entries":[]}' '{"next_id":1e0,"entries":[]}' '{"next_id":01,"entries":[]}' '{"next_id":"1","entries":[]}' \
  '{"next_id":true,"entries":[]}' '{"next_id":9007199254740992,"entries":[]}' '{"next_id":1,"entries":{}}' \
  '{"next_id":1,"entries":null}' '{"next_id":1,"entries":[],}' '{"next_id":1,"entries":[]}x' '{"next_id":1,"entries":[]}{}' \
  '{"next_id":1,"entries":[]' '{"next_id":1,"entries":[],"x":1}' '{"next_id":1,"next_id":1,"entries":[]}' \
  '{"next_id":1 "entries":[]}' '\357\273\277{"next_id":1,"entries":[]}' '{"next_id":1,"entries":[]}\0' '\v{"next_id":1,"entries":[]}' \
  "{\"next_id\":1,\"entries\":[$E]}" "{\"next_id\":3,\"entries\":[$E,$E]}" "{\"next_id\":3,\"entries\":[$E,]}" "{\"next_id\":3,\"entries\":[$E $E]}" \
  "{\"next_id\":9,\"entries\":[{\"id\":2,\"cents\":1,\"tag\":\"a\"},$E]}" '{"next_id":3,"entries":[1]}' '{"next_id":3,"entries":[{}]}'; do
  v 3 "$j" ""
done
for e in '"id":0,"cents":5,"tag":"a"' '"id":1,"cents":0,"tag":"a"' '"id":1,"cents":-5,"tag":"a"' '"id":1,"cents":5.0,"tag":"a"' \
  '"id":1,"cents":"5","tag":"a"' '"id":1,"cents":1000000000000000001,"tag":"a"' '"id":1,"cents":5,"tag":""' '"id":1,"cents":5,"tag":"A"' \
  '"id":1,"cents":5,"tag":1' "\"id\":1,\"cents\":5,\"tag\":\"${T32}6\"" '"id":1,"cents":5' '"id":1,"cents":5,"tag":"a","n":1' \
  '"id":1,"id":1,"cents":5,"tag":"a"' '"id":1,"cents":5,"tag":"a\\n"' '"id":1,"cents":5,"tag":"\\u0"' '"id":1,"cents":5,"tag":"a'; do
  v 3 "{\"next_id\":2,\"entries\":[{$e}]}" ""
done
for c in "add 1 a" "remove 1" total "total a" report; do t 3 "" $c; done
t 2 "" add 0 a; t 0 "1 1" split 2 2
# largest sum
rm ledger.json; for i in 1 2 3 4 5 6 7 8 9; do "$L" add 1000000000000000000 a >/dev/null; done
t 2 "" add 223372036854775808 a; t 0 "added 10" add 223372036854775807 a; t 0 $M total; t 0 "a $M 10" report; t 2 "" add 1 b
sed -i 's/ 223372036854775807/ 223372036854775808/' ledger.json; t 3 "" list
# operating system
for p in "$dir/none/x.json" "$dir" "$L/x" "" "new/" /; do
  export LEDGER_FILE="$p"
  for c in list total report "add 1 a" "remove 1"; do t 4 "" $c; done; t 0 "1 1" split 2 2; t 2 "" add x a
done
unset LEDGER_FILE; rm -f ledger.json; "$L" add 5 a >/dev/null
if [ "$(id -u)" != 0 ]; then
  chmod 444 ledger.json; t 4 "" add 1 a; t 4 "" remove 1; t 2 "" remove 7; t 0 5 total
  chmod 000 ledger.json; t 4 "" list; t 4 "" add 1 a; chmod 640 ledger.json
  chmod 555 .; t 4 "" add 1 a; t 2 "" remove 7; t 0 5 total; chmod 755 .
else echo "root: permission tests skipped"; chmod 640 ledger.json; fi
t 0 "added 2" add 1 a; [ "$(ls -A)" = ledger.json ] || bad "extra files: $(ls -A)"
[ "$(stat -c %a ledger.json)" = 640 ] || bad mode
mkdir real; ln -s real/l.json link; export LEDGER_FILE=link; t 0 "" list; t 0 "added 1" add 1 a; t 0 "added 2" add 2 a
[ -L link ] && [ -f real/l.json ] || bad link
LEDGER_FILE=$(printf '%0255d' 0); t 0 "added 1" add 1 a; unset LEDGER_FILE
echo junk > .ledger-0.tmp; t 0 "added 3" add 1 a; mkdir -p .ledger-0.tmp/x; t 0 "added 4" add 1 a; rm -r .ledger-0.tmp
export LEDGER_FILE=.ledger-0.tmp; t 0 "added 1" add 1 a; t 0 "added 2" add 1 a; t 0 2 total; unset LEDGER_FILE
"$L" list > /dev/full 2>/dev/null; [ $? = 4 ] || bad "full stdout"
# file size limit: 3000 entries do not fit in 8 blocks
rm -rf ledger.json .led*
awk 'BEGIN{printf "{\"next_id\":3001,\"entries\":[";for(i=1;i<=3000;i++)printf "%s{\"id\":%d,\"cents\":1,\"tag\":\"a\"}",(i>1?",":""),i;print "]}"}' > ledger.json
s=$(cksum ledger.json); (ulimit -f 8; "$L" add 1 a 2>/dev/null); [ $? = 4 ] || bad "size limit"
[ "$s" = "$(cksum ledger.json)" ] && [ ! -e .ledger-0.tmp ] || bad "size limit changed files"
fi
if [ "$1" = parallel ]; then
seq 400 | xargs -P 40 -I{} "$L" add 1 p > out || bad "parallel add"
[ "$(sort -u out | wc -l)" = 400 ] && [ "$("$L" total)" = 400 ] || bad "lost adds"
seq 200 | xargs -P 20 -I{} "$L" remove {} > out2 & p=$!
seq 200 | xargs -P 20 -I{} "$L" add 1 q > out3 || bad "parallel add 2"
wait $p || bad "parallel remove"
[ "$("$L" total p) $("$L" total q) $("$L" list | tail -1)" = "200 200 600 1 q" ] || bad "lost changes"
fi
if [ "$1" = kill ]; then
# kill at random moments, with a larger file so that writes take time
awk 'BEGIN{printf "{\"next_id\":100001,\"entries\":[";for(i=1;i<=100000;i++)printf "%s{\"id\":%d,\"cents\":1,\"tag\":\"a\"}",(i>1?",":""),i;print "]}"}' > ledger.json
temps=0
for i in $(seq 300); do
  "$L" add 1 k >/dev/null & p=$!; sleep 0.0$((RANDOM%3))$((RANDOM%10)); kill -9 $p; wait $p
  [ -e .ledger-0.tmp ] && temps=$((temps+1)); "$L" list >/dev/null || bad "broken after kill"
done 2>/dev/null
timeout 5 "$L" add 1 z >/dev/null || bad "blocked after kill"
[ -e .ledger-0.tmp ] && bad "stale temporary file"
echo "kills: $("$L" total k) of 300 adds finished, $temps left a temporary file"
fi
echo "$1: $count checks, $fails failures"; [ $fails = 0 ]
