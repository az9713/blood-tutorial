"""Black-box tests: python3 tests/test_ledger.py ./ledger  (works in a new folder below /tmp)."""
import json, os, random, resource, shutil, signal, stat, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

EXE = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "./ledger")
ROOT = tempfile.mkdtemp(prefix="ledger-test-", dir="/tmp")
F = os.path.join(ROOT, "l.json")
MAXID, MAXSUM, MAXC = 2**53 - 1, 2**63 - 1, 10**18
bad = checks = 0


def run(*args, path=F, cwd=ROOT, **kw):
    env = {k: v for k, v in os.environ.items() if k != "LEDGER_FILE"}
    if path is not None:
        env["LEDGER_FILE"] = path
    p = subprocess.run([EXE, *args], env=env, cwd=cwd, capture_output=True, timeout=60, **kw)
    return p.returncode, p.stdout, p.stderr


def check(cond, *what):
    global bad, checks
    checks += 1
    if not cond:
        bad += 1
        print("FAIL", *[repr(w)[:300] for w in what])


def put(data, path=F):
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())


def get(path=F):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as e:
        return type(e).__name__


def ok(out, *args, **kw):
    r = run(*args, **kw)
    check(r == (0, out.encode(), b""), args, r, out)


def err(code, *args, path=F, **kw):
    before = get(path) if path else None
    r = run(*args, path=path, **kw)
    check(r[0] == code and r[1] == b"" and r[2].startswith(b"error: ") and r[2].endswith(b"\n"), args, code, r)
    if path:
        check(get(path) == before, "changed", args)


def rm(path=F):
    if os.path.lexists(path):
        os.remove(path)


def basics():
    for c in (["list"], ["report"]):
        ok("", *c)
    ok("0\n", "total"); ok("0\n", "total", "food")
    check(os.listdir(ROOT) == [], "queries created", os.listdir(ROOT))
    ok("added 1\n", "add", "1250", "food"); ok("added 2\n", "add", "300", "bus")
    check(json.loads(get()) == {"next_id": 3, "entries": [{"id": 1, "cents": 1250, "tag": "food"}, {"id": 2, "cents": 300, "tag": "bus"}]}, get())
    ok("1 1250 food\n2 300 bus\n", "list"); ok("1550\n", "total"); ok("300\n", "total", "bus")
    ok("removed 2\n", "remove", "2"); err(2, "remove", "2"); ok("added 3\n", "add", "5", "z")
    ok("removed 1\n", "remove", "1"); ok("removed 3\n", "remove", "3")
    check(json.loads(get()) == {"next_id": 4, "entries": []}, get())
    ok("added 4\n", "add", str(MAXC), "a" * 32); ok("added 5\n", "add", "1", "-"); ok("added 6\n", "add", "1", "0")
    rm(); ok("added 1\n", "add", "7", "x", path=None); ok("1 7 x\n", "list", path="ledger.json"); rm(ROOT + "/ledger.json")


def usage():
    nums = ["", "0", "01", "+1", "-1", " 1", "1 ", "1.0", "1e3", "x", "1_0", "\u0661", "9" * 19, "9" * 20, "1" + "0" * 40, "1\n", b"\xff", "18446744073709551617"]
    tags = ["", "A", "a b", "a_b", "a" * 33, "\u00e9", "a\n", b"\xff", "a.b", "`", "{", "/", ":"]
    cases = [[], [""], ["nope"], ["LIST"], ["list", "x"], ["report", "x"], ["total", "a", "b"], ["add"], ["add", "1"], ["add", "1", "a", "b"],
             ["remove"], ["remove", "1", "2"], ["split"], ["split", "1"], ["split", "1", "2", "3"], ["--help"], [b"\xff"],
             ["add", str(MAXC + 1), "a"], ["remove", str(MAXID + 1)], ["split", "5", "1001"], ["split", str(MAXC + 1), "1"], ["remove", "1"], ["remove", str(MAXID)]]
    for n in nums:
        cases += [["add", n, "a"], ["remove", n], ["split", n, "3"], ["split", "3", n]]
    for t in tags:
        cases += [["add", "1", t], ["total", t]]
    for c in cases:
        err(2, *c)
    check(get() == "FileNotFoundError", "file made by an error")
    put("junk")
    for c in cases:  # arguments come before the file
        if c not in (["remove", "1"], ["remove", str(MAXID)]):
            err(2, *c)
            err(2, *c, path=ROOT + "/no/dir.json")
    rm()


def split():
    for c, p in [(100, 3), (1, 1), (2, 5), (1, 1000), (MAXC, 1000), (MAXC, 7), (1000, 1000), (999, 1000)] + [(random.randint(1, MAXC), random.randint(1, 1000)) for _ in range(30)]:
        q, r = divmod(c, p)
        ok(" ".join([str(q + 1)] * r + [str(q)] * (p - r)) + "\n", "split", str(c), str(p), path=random.choice([F, ROOT, ROOT + "/no/x"]))


E1 = '{"id":1,"cents":5,"tag":"a"}'


def wrap(entries, n="9"):
    return '{"next_id":%s,"entries":[%s]}' % (n, entries)


def validity():
    good = [(wrap(E1), "1 5 a\n"), (wrap(""), ""), (wrap("", "1"), ""), (wrap("", str(MAXID)), ""),
            (' \t\r\n{ "entries" : [ { "tag" : "a" , "id" : 1 , "cents" : 5 } ] , "next_id" : 2 } \r\n\t ', "1 5 a\n"),
            ('{"\\u006eext_id":2,"entries":[{"\\u0069d":1,"cents":5,"tag":"\\u0061\\u002D"}]}', "1 5 a-\n"),
            (wrap('{"id":3,"cents":%d,"tag":"%s"},{"id":8,"cents":1,"tag":"b"}' % (MAXC, "z" * 32)), "3 %d %s\n8 1 b\n" % (MAXC, "z" * 32)),
            (wrap(",".join('{"id":%d,"cents":%d,"tag":"a"}' % (i, MAXC) for i in range(1, 10)) + ',{"id":10,"cents":223372036854775807,"tag":"a"}', "11"), None)]
    for text, out in good:
        put(text)
        r = run("list")
        check(r[0] == 0 and (out is None or r[1] == out.encode()), text, r)
        check(get() == text.encode(), "list changed the file")
        check(run("add", "1", "q")[0] == (2 if out is None or str(MAXID) in text[:40] else 0), "add", text)
    e = lambda **k: json.dumps({**{"id": 1, "cents": 5, "tag": "a"}, **k})
    invalid = ["", " ", "null", "[]", "{}", "1", '"a"', "{", wrap(E1)[:-1], wrap(E1) + "x", wrap(E1) + "{}", wrap(E1) + "\0", "\ufeff" + wrap(E1), "\x0b" + wrap(E1), "\u00a0" + wrap(E1),
               '{"next_id":1}', '{"entries":[]}', '{"next_id":1,"entries":[],"x":1}', '{"next_id":1,"next_id":1,"entries":[]}', '{"next_id":1,"entries":[],"entries":[]}',
               '{"next_id":1,"entries":[],}', '{,"next_id":1,"entries":[]}', '{"next_id" 1,"entries":[]}', '{"next_id":1 "entries":[]}', '{"next_id":1,"entries":{}}', '{"next_id":1,"entries":null}',
               "{'next_id':1,'entries':[]}", '{next_id:1,"entries":[]}', '{"Next_id":1,"entries":[]}', '[{"next_id":1,"entries":[]}]', '{"next_id":1,"entries":[]}//',
               wrap(E1 + ","), wrap("," + E1), wrap(E1 + E1), wrap(E1 + "," + E1), wrap("1"), wrap("[]"), wrap("{}"), wrap("null"),
               wrap(e(id=2) + "," + e(id=1)), wrap(e(id=9)), wrap(e(id=10)), wrap(e(id=0)), wrap(e(id=-1)), wrap(e(id=1.5)), wrap(e(id=1.0)), wrap(e(id="1")), wrap(e(id=None)), wrap(e(id=True)),
               wrap(e(cents=0)), wrap(e(cents=-5)), wrap(e(cents=5.0)), wrap(e(cents="5")), wrap(e(cents=MAXC + 1)), wrap(e(cents=10**30)), wrap(e(cents=2**64 + 5)), wrap(e(cents=[])),
               wrap(e(tag="")), wrap(e(tag="A")), wrap(e(tag="a_b")), wrap(e(tag="a" * 33)), wrap(e(tag="\u00e9")), wrap(e(tag=5)), wrap(e(tag=None)), wrap(e(tag="a\n")), wrap(e(x=1)),
               wrap('{"id":1,"cents":5}'), wrap('{"id":1,"tag":"a"}'), wrap('{"cents":5,"tag":"a"}'), wrap('{"id":1,"id":1,"cents":5,"tag":"a"}'), wrap('{"id":1,"cents":5,"tag":"a","tag":"a"}'),
               wrap('{"id":1,"cents":5,"cents":5,"tag":"a"}'), wrap('{"id":01,"cents":5,"tag":"a"}'), wrap('{"id":1,"cents":05,"tag":"a"}'), wrap('{"id":1,"cents":+5,"tag":"a"}'), wrap('{"id":1,"cents":5e0,"tag":"a"}'),
               wrap('{"id":1,"cents":5 5,"tag":"a"}'), wrap('{"id":1,"cents":,"tag":"a"}'), wrap('{"id":1,"cents":5,"tag":"\\u00"}'), wrap('{"id":1,"cents":5,"tag":"\\x61"}'), wrap('{"id":1,"cents":5,"tag":"\\'),
               '{"next_id":2,"entries":[{"id":1,"cents":5,"tag":"\\u', wrap('{"id":1,"cents":5,"tag":"\\u0161"}'), wrap('{"id":1,"cents":5,"tag":"a\0"}'), wrap('{"id":1,"cents":5,"tag":"a}'),
               wrap("", "0"), wrap("", "-1"), wrap("", "1.0"), wrap("", '"1"'), wrap("", str(MAXID + 1)), wrap("", "1e2"), wrap("", "null"), wrap("", "9" * 50), wrap("", "01"),
               wrap(",".join(e(id=i, cents=MAXC) for i in range(1, 11)), "11"), wrap(",".join(e(id=i, cents=MAXC) for i in range(1, 25)), "50"),
               wrap(",".join(e(id=i, cents=MAXC) for i in range(1, 10)) + "," + e(id=10, cents=223372036854775808), "11"),
               b"\xff\xfe", wrap("").encode("utf-16"), b'{"next_id":1,"entries":[]}\xff', "[" * 200000, '{"a":' * 100000]
    for text in invalid:
        put(text)
        for c in (["list"], ["total"], ["total", "a"], ["report"], ["add", "1", "a"], ["remove", "1"]):
            err(3, *c)
    base = '{"next_id": 3, "entries": [{"id": 1, "cents": 12, "tag": "fo-"}]}'
    for i in range(len(base)):  # every truncation is refused
        put(base[:i]); err(3, "total")
    rm()


def limits():
    put(wrap("", str(MAXID))); err(2, "add", "1", "a")
    put(wrap("", str(MAXID - 1))); ok("added %d\n" % (MAXID - 1), "add", "1", "a"); err(2, "add", "1", "a"); ok("removed %d\n" % (MAXID - 1), "remove", str(MAXID - 1)); err(2, "add", "1", "a")
    rm()
    for i in range(9):
        ok("added %d\n" % (i + 1), "add", str(MAXC), "a")
    err(2, "add", str(MAXC), "a"); err(2, "add", "223372036854775808", "a"); ok("added 10\n", "add", "223372036854775807", "b"); err(2, "add", "1", "a")
    ok("%d\n" % MAXSUM, "total"); ok("a %d 9\nb 223372036854775807 1\n" % (9 * MAXC), "report")
    rm()


def system():
    d = ROOT + "/d"; os.mkdir(d); put("x", ROOT + "/file")
    allc = (["list"], ["total"], ["total", "a"], ["report"], ["add", "1", "a"], ["remove", "1"])
    for p in (ROOT + "/no/x.json", d, d + "/", d + "/.", ROOT + "/file/x", d + "/new/", "", "/", d + "/" + "n" * 300):
        for c in allc:
            err(4, *c, path=p)
    check(os.listdir(d) == [], os.listdir(d))
    long = d + "/" + "n" * 255
    ok("added 1\n", "add", "1", "a", path=long); ok("1 1 a\n", "list", path=long); rm(long)
    raw = os.fsencode(d) + b"/\xff \xe9.json"
    ok("added 1\n", "add", "1", "a", path=raw); ok("1 1 a\n", "list", path=raw); os.remove(raw)
    ok("added 1\n", "add", "1", "a", path="d/rel.json"); rm(d + "/rel.json")
    for name in (".ledger-new.tmp", ".ledger-new.tmp2"):
        ok("added 1\n", "add", "1", "a", path=d + "/" + name); ok("added 2\n", "add", "1", "a", path=name, cwd=d)
        ok("1 1 a\n2 1 a\n", "list", path=d + "/" + name); rm(d + "/" + name)
    # links
    os.mkdir(ROOT + "/e"); os.symlink("../e/real.json", d + "/link"); os.symlink("link", d + "/link2")
    ok("", "list", path=d + "/link2"); ok("added 1\n", "add", "1", "a", path=d + "/link2"); ok("added 2\n", "add", "1", "b", path=d + "/link")
    check(os.path.islink(d + "/link") and os.path.islink(d + "/link2") and os.path.isfile(ROOT + "/e/real.json"), "links replaced")
    ok("1 1 a\n2 1 b\n", "list", path=ROOT + "/e/real.json")
    os.symlink("loop", d + "/loop"); os.symlink("/no/such/x", d + "/dang")
    for c in allc:
        err(4, *c, path=d + "/loop"); err(4, *c, path=d + "/dang")
    # fifo and device do not hang
    os.mkfifo(d + "/fifo")
    for c in allc:
        check(run(*c, path=d + "/fifo")[0] in (3, 4), "fifo"); check(run(*c, path="/dev/null")[0] == 3, "/dev/null")
    # permission bits stay
    put(wrap("")); os.chmod(F, 0o640); ok("added 9\n", "add", "1", "a"); check(stat.S_IMODE(os.stat(F).st_mode) == 0o640, "mode")
    if os.geteuid() != 0:
        os.chmod(F, 0o444); err(4, "add", "1", "a"); err(4, "remove", "9"); err(2, "remove", "77"); ok("1\n", "total")
        os.chmod(F, 0)
        r = run("list"); check(r[0] == 4 and r[1] == b"", r); r = run("add", "1", "a"); check(r[0] == 4, r)
        os.chmod(F, 0o644); put(wrap(E1), d + "/ro.json"); os.chmod(d, 0o555)
        ok("5\n", "total", path=d + "/ro.json"); err(4, "add", "1", "a", path=d + "/ro.json"); err(4, "remove", "1", path=d + "/ro.json"); err(2, "remove", "2", path=d + "/ro.json"); err(4, "add", "1", "a", path=d + "/n.json")
        os.chmod(d, 0o755)
    # disk full (file size limit), output error
    before = get()
    lim = lambda: (signal.signal(signal.SIGXFSZ, signal.SIG_IGN), resource.setrlimit(resource.RLIMIT_FSIZE, (10, 10)))
    r = run("add", "1", "a", preexec_fn=lim); check(r[0] == 4 and get() == before, r)
    with open("/dev/full", "w") as full:
        p = subprocess.run([EXE, "total"], env={"LEDGER_FILE": F}, stdout=full, stderr=subprocess.PIPE); check(p.returncode != 0 and p.stderr.startswith(b"error: "), p)
    check(not [n for n in os.listdir(ROOT) if n.startswith(".ledger")], "temp left", os.listdir(ROOT))
    rm(); shutil.rmtree(d); shutil.rmtree(ROOT + "/e"); rm(ROOT + "/file")


def model():
    rng = random.Random(5)
    for _ in range(12):
        rm(); nid, es = 1, []
        tags = ["a", "ab", "b", "-", "0", "a-", "a0", "zz", "q" * 32]
        for _ in range(60):
            k = rng.random()
            if k < .6:
                c, t = rng.choice([1, 2, 3, 10, rng.randint(1, 10**17)]), rng.choice(tags)
                ok("added %d\n" % nid, "add", str(c), t); es.append((nid, c, t)); nid += 1
            elif k < .8 and es:
                e = rng.choice(es); es.remove(e); ok("removed %d\n" % e[0], "remove", str(e[0]))
            else:
                err(2, "remove", str(nid + rng.randint(0, 3)))
            if rng.random() < .3:
                if rng.random() < .3 and es:
                    put(json.dumps({"entries": [{"tag": t, "cents": c, "id": i} for i, c, t in es], "next_id": nid}, indent=rng.choice([None, 1, "\t"])))
                ok("".join("%d %d %s\n" % e for e in es), "list"); ok("%d\n" % sum(e[1] for e in es), "total")
                t = rng.choice(tags); ok("%d\n" % sum(e[1] for e in es if e[2] == t), "total", t)
                g = {}
                for _, c, t in es:
                    s = g.setdefault(t, [0, 0]); s[0] += c; s[1] += 1
                ok("".join("%s %d %d\n" % (t, s, n) for t, (s, n) in sorted(g.items(), key=lambda x: (-x[1][0], x[0]))), "report")
    rm()


def parallel():
    t0 = time.time()
    with ThreadPoolExecutor(40) as ex:
        r = list(ex.map(lambda i: run("add", str(i + 1), "t%d" % (i % 7)), range(600)))
    check(all(x[0] == 0 for x in r), [x for x in r if x[0]][:3])
    ids = [int(x[1].split()[1]) for x in r]
    check(sorted(ids) == list(range(1, 601)), "ids")
    check(sorted(e["cents"] for e in json.loads(get())["entries"]) == list(range(1, 601)), "lost")
    with ThreadPoolExecutor(40) as ex:
        jobs = [("remove", str(i)) for i in range(1, 301)] + [("add", "1", "n")] * 300 + [("total",)] * 100 + [("list",)] * 100
        random.shuffle(jobs)
        r = list(ex.map(lambda j: run(*j), jobs))
    check(all(x[0] == 0 for x in r), [x for x in r if x[0]][:3])
    check([e["id"] for e in json.loads(get())["entries"]] == list(range(301, 901)), "mixed")
    print("parallel: %.1fs for 1400 commands" % (time.time() - t0)); rm()


def kills():
    n = 4000
    put(json.dumps({"next_id": n + 1, "entries": [{"id": i, "cents": 1, "tag": "abc"} for i in range(1, n + 1)]}))
    env = {"LEDGER_FILE": F}; done = killed = 0; last = n
    for i in range(400):
        p = subprocess.Popen([EXE, "add", "1", "k"], env=env, stdout=subprocess.PIPE)
        time.sleep(random.random() * .006); p.kill(); out = p.communicate()[0]
        d = json.loads(get()); ids = [e["id"] for e in d["entries"]]
        check(ids[-1] in (last, last + 1) and d["next_id"] == ids[-1] + 1 and len(ids) == ids[-1], "torn", ids[-1], last)
        check(not out or ids[-1] == last + 1, "reported but lost")
        done += ids[-1] - last; killed += p.returncode == -9; last = ids[-1]
    print("kills: %d killed, %d of 400 adds landed" % (killed, done))
    ok("added %d\n" % (last + 1), "add", "1", "k")
    check([x for x in os.listdir(ROOT) if x != "l.json"] == [], "left over", os.listdir(ROOT)); rm()
    # a stopped holder makes others wait; killing it frees them
    put("garbage", ROOT + "/.ledger-new.tmp"); ok("added 1\n", "add", "1", "a"); rm()


def speed():
    n = 300000
    put(json.dumps({"next_id": n + 1, "entries": [{"id": i, "cents": i, "tag": "tag-%d" % (i * 7919 % 5000)} for i in range(1, n + 1)]}))
    for c in (["list"], ["total"], ["total", "tag-3"], ["report"], ["add", "1", "a"], ["remove", "5"]):
        t = time.time(); r = run(*c); print("speed %d entries %-18s %.3fs" % (n, " ".join(c), time.time() - t)); check(r[0] == 0, r[0])
    rm(); t = time.time()
    for _ in range(100):
        run("add", "1", "a")
    print("speed: %.2f ms for each small add" % ((time.time() - t) * 10)); rm()


try:
    for t in (basics, usage, split, validity, limits, system, model, parallel, kills, speed):
        t()
finally:
    shutil.rmtree(ROOT, ignore_errors=True)
print("%d checks, %d failed" % (checks, bad))
sys.exit(bad != 0)
