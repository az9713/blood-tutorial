#!/bin/sh
# The judge for project 5. It exits 0 only if all the expected results occur.
set -u; bad=0; T=$(mktemp -d); mkdir -p out
say() { if [ "$1" = 0 ]; then echo "PASS $2"; else echo "FAIL $2"; bad=1; fi; }
blood check >"$T/log" 2>&1; say $? "check"
blood lint >"$T/log" 2>&1; say $? "lint"
blood test >"$T/log" 2>&1; say $? "3 tests: $(tail -1 "$T/log")"
blood build server.main -o out/folder-mcp >"$T/log" 2>&1; say $? "build the server"

# The official MCP Inspector lists and calls each tool. tap.sh records the messages in the two directions.
INSPECTOR=@modelcontextprotocol/inspector@2.21.0
export MCP_CATALOG_PATH="$T/catalog.json" npm_config_update_notifier=false
mkdir -p "$T/top/f/sub"; echo "outside" >"$T/top/secret"; ln -s ../secret "$T/top/f/link"
printf 'alpha\nbeta\n' >"$T/top/f/a.txt"; printf 'beta two\n' >"$T/top/f/sub/b.txt"
printf '#!/bin/sh\ntee -a "%s/req" | "%s/out/folder-mcp" "%s/top/f" | tee -a "%s/res"\n' "$T" "$PWD" "$T" "$T" >"$T/tap.sh"; chmod +x "$T/tap.sh"
inspector() { npx -y --prefer-offline $INSPECTOR --cli "$T/tap.sh" --method "$@"; }
# The first download can fail with a TLS error, so try it again.
for i in 1 2 3 4 5 6 7 8; do npx -y --prefer-offline $INSPECTOR --cli --version >"$T/log" 2>&1 && break; done
grep -q '^2.21.0$' "$T/log"; say $? "Inspector $INSPECTOR starts"
inspector tools/list >"$T/i1" 2>"$T/e1" & p1=$!
inspector tools/call --tool-name list >"$T/i2" 2>"$T/e2" & p2=$!
inspector tools/call --tool-name search --tool-arg text=beta >"$T/i3" 2>"$T/e3" & p3=$!
wait $p1; wait $p2; wait $p3
inspector tools/call --tool-name read --tool-arg path=a.txt >"$T/i4" 2>"$T/e4" & p1=$!
inspector tools/call --tool-name read --tool-arg path=link >"$T/i5" 2>"$T/e5" & p2=$!
inspector tools/call --tool-name read --tool-arg path=../secret >"$T/i6" 2>"$T/e6" & p3=$!
wait $p1; wait $p2; wait $p3
python3 - "$T" <<'P' || bad=1
import json, sys
T, bad = sys.argv[1], 0
def check(name, test):
    global bad
    try: ok = test()
    except Exception as e: ok, name = False, "%s (%r)" % (name, e)
    bad += not ok
    print(("PASS " if ok else "FAIL ") + name)
out = lambda n: json.load(open("%s/i%d" % (T, n)))
check("Inspector: tools/list shows list, read, search, all with readOnlyHint", lambda: sorted((t["name"], t["annotations"]["readOnlyHint"]) for t in out(1)["tools"]) == [("list", True), ("read", True), ("search", True)])
check("Inspector: list", lambda: out(2)["structuredContent"] == {"entries": [{"name": "a.txt", "kind": "file"}, {"name": "link", "kind": "symlink"}, {"name": "sub", "kind": "dir"}], "truncated": False})
check("Inspector: search", lambda: sorted((h["path"], h["line"], h["text"]) for h in out(3)["structuredContent"]["hits"]) == [("a.txt", 2, "beta"), ("sub/b.txt", 1, "beta two")])
check("Inspector: read", lambda: out(4) == {"content": [{"type": "text", "text": "alpha\nbeta\n"}]})
check("Inspector: read of a link and of ../secret is an error", lambda: all(out(n)["isError"] is True and "outside" not in json.dumps(out(n)) for n in (5, 6)))
# A server that does not support the requested version must answer with a different one. Thus equal means supported.
asked = {json.loads(l)["params"]["protocolVersion"] for l in open(T + "/req") if '"initialize"' in l}
given = [json.loads(l)["result"]["protocolVersion"] for l in open(T + "/res") if '"protocolVersion"' in l]
check("Inspector asks for protocol %s and the server agrees (%d sessions)" % (sorted(asked), len(given)), lambda: len(asked) == 1 and len(given) == 6 and set(given) == asked)
sys.exit(bad > 0)
P

python3 judge.py out/folder-mcp || bad=1


# One copy of the code gets one change at a time, because the second build in the same folder is much faster.
D=$PWD; mkdir "$T/w"; cd "$T/w" || exit 9
plant() { # plant NAME FILE SED
    cp -r "$D/workspace.blood" "$D/package.lock" "$D/core" "$D/server" .; sed -i "$3" "$2"
    if cmp -s "$2" "$D/$2"; then echo "FAIL $1 did not change the code"; bad=1; return 1; fi
}
# Mutants: put a mistake in the real code. The judge must print FAIL for the named check.
mutant() { # mutant NAME FILE SED
    plant "$@" || return
    blood build server.main -o "$T/bin-$1" >"$T/log" 2>&1 || { echo "FAIL mutant $1 does not compile"; bad=1; }
}
caught() { # caught NAME EXPECTED-FAIL
    python3 "$D/judge.py" "$T/bin-$1" >"$T/out-$1" 2>&1
    if grep -qE "^FAIL $2" "$T/out-$1"; then echo "PASS mutant $1 is caught by $(grep -c ^FAIL "$T/out-$1") checks, for example: $(grep -E "^FAIL $2" "$T/out-$1" | cut -c6-)"
    else echo "FAIL mutant $1 survived"; return 1; fi
}
# Code that the compiler must refuse. This is the part of "read-only" that the signatures prove.
refuse() { # refuse NAME FILE SED MESSAGE
    plant "$@" || return
    if blood check >"$T/log" 2>&1; then echo "FAIL code $1 compiles"; bad=1
    else grep -qE "$4" "$T/log"; say $? "the compiler refuses $1: $(grep rejected "$T/log" | head -1 | cut -c1-160)"; fi
}
O=server/main.blood; V='^    let visits: u64 = 0$'
refuse fs-write-in-a-tool core/tools.blood "s/$V/&\n    std.sys.Fs.remove(\"a.txt\") catch { _ => () }/" 'service_wiring.*`std.sys.Fs`'
refuse c-library-in-a-tool core/tools.blood "s/$V/&\n    std.os.unlink_bytes_quiet(\"a.txt\")/" 'service_wiring.*`std.os.Libc`'
refuse path-without-check $O 's/^    let runner = .*$/&\n    let _ = folder.Path { names: [".."] }/' 'privacy_violation'
mutant follow-links $O 's/open_dir_at_nofollow/open_dir_at/; s/ | std.os.o_nofollow()//'
mutant no-dotdot-check core/path.blood '/if name == ".."/d'
mutant fifo-can-block $O 's/ | std.os.O_NONBLOCK//'
# Check first, open later: correct for a quiet folder, wrong when another program changes it.
mutant check-then-open $O 's/^\( *\)let next = try dir.open_dir_at_nofollow(name)$/\1let link = std.sys.stat_meta(dir.fstatat(name, std.os.AT_SYMLINK_NOFOLLOW) ?? std.sys.zero_stat()).kind is .Symlink\n\1let next = if link { try dir.open_dir_at_nofollow(name) } else { try dir.open_dir_at(name) }/'
# The compiler accepts this write in `Disk`: `needs { std.os.Libc }` does not say read or write. Only the judge finds it.
mutant create-on-read $O 's/std.os.O_RDONLY |/std.os.O_RDONLY | std.os.O_CREAT |/'
caught fifo-can-block 'read refuses .*: FIFO' >"$T/m3" & p3=$!
caught follow-links 'read refuses .*: file link that leaves' >"$T/m1" & p1=$!
caught no-dotdot-check 'read refuses .*: dotdot file' >"$T/m2" & p2=$!
wait $p1 || bad=1; wait $p2 || bad=1
caught check-then-open '20000 reads' >"$T/m4" & p1=$!
caught create-on-read 'all files are the same' >"$T/m5" & p2=$!
for p in $p1 $p2 $p3; do wait $p || bad=1; done; cat "$T"/m[1-5]
rm -rf "$T"; exit $bad
