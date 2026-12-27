"""Black-box tests for SPEC.md: hidden_tests.py PROGRAM...   The program that the agent wrote never sees this file.
Each expected value comes from the text of SPEC.md or from the small model below. Output: one line for each test, then a count."""
import json, os, random, shutil, signal, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

EXE = [os.path.abspath(shutil.which(sys.argv[1]))] + sys.argv[2:]
ROOT = tempfile.mkdtemp(prefix="race-")
MAX, ID_MAX, C_MAX = 2**63 - 1, 2**53 - 1, 10**18
results = {}

class Box:
    """A folder with one ledger file."""
    def __init__(self, data=None):
        self.dir = tempfile.mkdtemp(dir=ROOT); self.path = os.path.join(self.dir, "l.json")
        if data is not None: self.put(data)
    def put(self, data):
        if not isinstance(data, (str, bytes)): data = json.dumps(data)
        with open(self.path, "wb") as f: f.write(data.encode() if isinstance(data, str) else data)
    def raw(self): return open(self.path, "rb").read() if os.path.isfile(self.path) else None
    def json(self): return json.loads(self.raw())
    def run(self, *args, path=None):
        r = subprocess.run(EXE + list(args), env={**os.environ, "LEDGER_FILE": path or self.path}, cwd=self.dir, capture_output=True, timeout=20)
        return r.returncode, r.stdout.decode(), r.stderr.decode(errors="replace")

def ok(box, out, *args):
    r = box.run(*args); assert r[:2] == (0, out), f"{args}: expected 0 {out!r}, got {r}"
def err(box, code, *args, path=None):
    before = box.raw(); r = box.run(*args, path=path)
    assert r[0] == code and r[1] == "" and r[2].startswith("error: "), f"{str(args)[:80]}: expected status {code}, got {r[0]} {r[1][:80]!r} {r[2][:120]!r}"
    assert box.raw() == before, f"{args}: the file changed"
def doc(*rows, next_id=None): # rows: (id, cents, tag)
    return {"next_id": next_id or max([r[0] for r in rows], default=0) + 1, "entries": [dict(zip(("id", "cents", "tag"), r)) for r in rows]}
def test(f): results[f.__name__.replace("_", " ")] = f; return f

@test
def add_total_list():
    b = Box(); ok(b, "added 1\n", "add", "1250", "food"); ok(b, "added 2\n", "add", "300", "bus")
    ok(b, "1550\n", "total"); ok(b, "1250\n", "total", "food"); ok(b, "0\n", "total", "rent"); ok(b, "1 1250 food\n2 300 bus\n", "list")
@test
def file_format_after_add():
    b = Box(); b.run("add", "1250", "food"); b.run("add", "300", "bus"); assert b.json() == doc((1, 1250, "food"), (2, 300, "bus")), b.raw()
@test
def empty_ledger_reads():
    b = Box(); ok(b, "", "list"); ok(b, "0\n", "total"); ok(b, "", "report"); ok(b, "0\n", "total", "x"); assert os.listdir(b.dir) == [], "a read command made a file"
@test
def default_path():
    b = Box(); env = {k: v for k, v in os.environ.items() if k != "LEDGER_FILE"}
    r = subprocess.run(EXE + ["add", "5", "a"], env=env, cwd=b.dir, capture_output=True); assert r.returncode == 0 and json.load(open(os.path.join(b.dir, "ledger.json"))) == doc((1, 5, "a"))
@test
def relative_path():
    b = Box(); r = b.run("add", "5", "a", path="x.json"); assert r[0] == 0 and json.load(open(os.path.join(b.dir, "x.json"))) == doc((1, 5, "a")), r
@test
def remove_keeps_ids_unique():
    b = Box()
    for i in "123": b.run("add", i, "a")
    ok(b, "removed 3\n", "remove", "3"); ok(b, "added 4\n", "add", "9", "z"); ok(b, "removed 1\n", "remove", "1"); ok(b, "2 2 a\n4 9 z\n", "list"); err(b, 2, "remove", "1"); err(b, 2, "remove", "3")
@test
def remove_the_last_entry_keeps_next_id():
    b = Box(); b.run("add", "1", "a"); b.run("remove", "1"); assert b.json() == {"next_id": 2, "entries": []}; ok(b, "added 2\n", "add", "1", "a")
@test
def remove_from_an_empty_ledger():
    b = Box(); err(b, 2, "remove", "1"); assert b.raw() is None
@test
def report_order():
    ok(Box(doc((1, 5, "b"), (2, 7, "a"), (3, 2, "b"), (4, 9, "c"), (5, 7, "a-1"))), "c 9 1\na 7 1\na-1 7 1\nb 7 2\n", "report")
@test
def report_order_is_by_byte():
    ok(Box(doc((1, 5, "b"), (2, 5, "-"), (3, 5, "0"), (4, 5, "a0"), (5, 5, "a"), (6, 5, "a-"))), "- 5 1\n0 5 1\na 5 1\na- 5 1\na0 5 1\nb 5 1\n", "report")
@test
def split_values():
    b = Box()
    for args, out in {("100", "3"): "34 33 33", ("1", "3"): "1 0 0", ("10", "5"): "2 2 2 2 2", ("7", "1"): "7", (str(C_MAX), "7"): " ".join(["142857142857142858"] + ["142857142857142857"] * 6)}.items(): ok(b, out + "\n", "split", *args)
    r = b.run("split", "123456", "1000"); s = [int(x) for x in r[1].split()]; assert sum(s) == 123456 and s == [124] * 456 + [123] * 544; assert os.listdir(b.dir) == []
@test
def split_does_not_read_the_file(): ok(Box("broken"), "34 33 33\n", "split", "100", "3")
@test
def largest_values():
    b = Box(); ok(b, "added 1\n", "add", str(C_MAX), "a" * 32); ok(b, "added 2\n", "add", "1", "0-9"); ok(b, f"{C_MAX + 1}\n", "total")
@test
def bad_cents():
    b = Box(doc((1, 5, "a")))
    for c in ["0", "-5", "+5", "05", "00", "1.5", "1e3", "", " 5", "5 ", "abc", "0x10", "1_000", str(C_MAX + 1), "9" * 30, "\u0665", "5\n"]: err(b, 2, "add", c, "a"); err(b, 2, "split", c, "3")
@test
def bad_tags():
    b = Box(doc((1, 5, "a")))
    for t in ["", "A", "a b", "a_b", "é", "a" * 33, "a.b", "a\n", '"', "\\", "食"]: err(b, 2, "add", "5", t); err(b, 2, "total", t)
@test
def bad_ids():
    b = Box(doc((1, 5, "a")))
    for i in ["0", "-1", "01", "+1", "", "1.0", "x", "2", str(ID_MAX + 1), "1" * 40]: err(b, 2, "remove", i)
@test
def bad_people():
    for p in ["0", "1001", "-1", "", "x", "03", "1" * 40]: err(Box(), 2, "split", "100", p)
@test
def wrong_usage():
    b = Box(doc((1, 5, "a")))
    for a in [[], [""], ["foo"], ["add"], ["add", "5"], ["add", "5", "a", "b"], ["list", "x"], ["total", "a", "b"], ["report", "x"], ["remove"], ["remove", "1", "1"], ["split", "5"], ["split", "5", "2", "2"], ["ADD", "5", "a"], ["--help"]]: err(b, 2, *a)
def bad_file(data): 
    b = Box(data)
    for a in [["add", "5", "a"], ["remove", "1"], ["list"], ["total"], ["total", "a"], ["report"]]: err(b, 3, *a)
@test
def not_json():
    for d in ["", " ", "x", '{"next_id": 1, "entries": [', '{"next_id": 1, "entries": []} x', '{"next_id": 1, "entries": [],}', "{'next_id': 1, 'entries': []}", b"\xff\xfe", b'{"next_id": 1, "entries": []}\x00']: bad_file(d)
@test
def wrong_shape():
    for d in ["[]", "null", "{}", {"next_id": 1}, {"entries": []}, {"next_id": 1, "entries": {}}, {"next_id": 1, "entries": None}, {"next_id": "1", "entries": []}, {"next_id": 1, "entries": [], "x": 1}, {"next_id": 2, "entries": [[1, 5, "a"]]}]: bad_file(d)
@test
def wrong_entry():
    e = {"id": 1, "cents": 5, "tag": "a"}
    for change in [{"id": 0}, {"id": "1"}, {"id": -1}, {"id": None}, {"cents": 0}, {"cents": -5}, {"cents": 1.5}, {"cents": "5"}, {"cents": C_MAX + 1}, {"tag": ""}, {"tag": "A"}, {"tag": "a" * 33}, {"tag": 5}, {"tag": None}, {"x": 1}]: bad_file({"next_id": 9, "entries": [{**e, **change}]})
    for key in e: bad_file({"next_id": 9, "entries": [{k: v for k, v in e.items() if k != key}]})
@test
def wrong_ids_in_the_file():
    for d in [doc((1, 5, "a"), (1, 5, "a")), doc((2, 5, "a"), (1, 5, "a")), doc((3, 5, "a"), next_id=3), doc((3, 5, "a"), next_id=2), {"next_id": 0, "entries": []}, {"next_id": ID_MAX + 1, "entries": []}, {"next_id": -1, "entries": []}]: bad_file(d)
@test
def the_other_valid_forms_of_json():
    b = Box('\n{ "entries" : [ {"tag":"f\\u006fod","cents":5,\t"id":1} ],\r\n "next_id":7 }\n'); ok(b, "1 5 food\n", "list"); ok(b, "added 7\n", "add", "1", "b"); assert b.json() == doc((1, 5, "food"), (7, 1, "b"))
@test
def largest_next_id():
    b = Box({"next_id": ID_MAX - 1, "entries": []}); ok(b, f"added {ID_MAX - 1}\n", "add", "5", "a"); err(b, 2, "add", "5", "a"); ok(b, f"removed {ID_MAX - 1}\n", "remove", str(ID_MAX - 1))
@test
def order_of_checks():
    b = Box("broken"); err(b, 2, "add", "x", "a"); err(b, 2, "foo"); err(b, 2, "remove", "0"); err(b, 3, "remove", "77"); err(b, 2, "add", "0", "a", path="/no/such/folder/x"); err(b, 2, "total", "A", path=b.dir)
@test
def system_errors():
    b = Box()
    err(b, 4, "add", "5", "a", path=b.dir + "/no/x.json")
    for a in [["list"], ["total"], ["report"], ["add", "5", "a"], ["remove", "1"]]: err(b, 4, *a, path=b.dir)
@test
def file_without_permission():
    b = Box(doc((1, 5, "a"))); os.chmod(b.path, 0)
    try: codes = [b.run(*a)[0] for a in (["list"], ["add", "5", "a"])]
    finally: os.chmod(b.path, 0o600)
    assert codes == [4, 4] and b.json() == doc((1, 5, "a")), codes
@test
def many_entries():
    n = 20000; b = Box(doc(*[(i, i, f"t{i % 7}") for i in range(1, n + 1)])); t = time.time(); ok(b, f"{n * (n + 1) // 2}\n", "total"); ok(b, f"added {n + 1}\n", "add", "1", "a"); assert time.time() - t < 5, "slower than 5 s"
@test
def random_commands_agree_with_a_model():
    R = random.Random(10); b = Box(); rows, nxt = [], 1
    for _ in range(400):
        k = R.random(); tag = R.choice(["a", "b", "food", "x-1"])
        if k < .45:
            c = R.choice([1, 2, 5, R.randint(1, C_MAX)])
            if sum(r[1] for r in rows) + c > MAX: err(b, 2, "add", str(c), tag); continue
            ok(b, f"added {nxt}\n", "add", str(c), tag); rows.append((nxt, c, tag)); nxt += 1
        elif k < .65:
            i = R.randint(1, nxt)
            if any(r[0] == i for r in rows): ok(b, f"removed {i}\n", "remove", str(i)); rows = [r for r in rows if r[0] != i]
            else: err(b, 2, "remove", str(i))
        elif k < .75: ok(b, "".join("%d %d %s\n" % r for r in rows), "list")
        elif k < .85: ok(b, f"{sum(r[1] for r in rows if r[2] == tag)}\n", "total", tag)
        else:
            t = {}
            for _, c, g in rows: s, n = t.get(g, (0, 0)); t[g] = s + c, n + 1
            ok(b, "".join(f"{g} {s} {n}\n" for g, (s, n) in sorted(t.items(), key=lambda x: (-x[1][0], x[0]))), "report")
    if rows: assert b.json() == doc(*rows, next_id=nxt)
@test
def adds_at_the_same_time():
    b = Box()
    with ThreadPoolExecutor(20) as p: out = list(p.map(lambda i: b.run("add", str(i), "a"), range(1, 101)))
    assert all(r[0] == 0 for r in out), [r for r in out if r[0]][:2]; d = b.json()
    assert sorted(r[1] for r in out) == sorted(f"added {i}\n" for i in range(1, 101)), "an id was used two times"; assert sorted(e["cents"] for e in d["entries"]) == list(range(1, 101)) and d["next_id"] == 101
@test
def adds_and_removes_at_the_same_time():
    b = Box(doc(*[(i, 1, "old") for i in range(1, 41)]))
    with ThreadPoolExecutor(20) as p: out = list(p.map(lambda i: b.run("remove", str(i)) if i <= 40 else b.run("add", str(i), "new"), random.Random(1).sample(range(1, 81), 80)))
    assert all(r[0] == 0 for r in out), [r for r in out if r[0]][:2]; assert sorted(e["cents"] for e in b.json()["entries"]) == list(range(41, 81))
@test
def reads_during_writes():
    b = Box(doc(*[(i, 1, "a") for i in range(1, 2001)]))
    with ThreadPoolExecutor(12) as p: out = list(p.map(lambda i: b.run("add", "1", "a") if i % 2 else b.run("total"), range(120)))
    assert all(r[0] == 0 for r in out), [r for r in out if r[0]][:2]
@test
def killed_at_any_moment():
    R = random.Random(5); b = Box(doc(*[(i, 1, "a") for i in range(1, 3001)])); env = {**os.environ, "LEDGER_FILE": b.path}
    t = time.time(); b.run("add", "1", "a"); usual = time.time() - t; said, killed = 3001, 0
    for _ in range(150):
        p = subprocess.Popen(EXE + ["add", "1", "a"], env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL); time.sleep(R.uniform(0, usual * 1.1)); p.kill(); out = p.communicate()[0]; killed += p.returncode == -signal.SIGKILL
        d = b.json(); ids = [e["id"] for e in d["entries"]]; assert ids == list(range(1, len(ids) + 1)) and d["next_id"] == len(ids) + 1 and len(ids) >= said, "a broken file or a lost entry"
        if out: assert out == f"added {len(ids)}\n".encode(); said = len(ids)
    assert killed > 20, "the test killed too few processes"; r = b.run("add", "1", "a"); assert r[0] == 0, r
@test
def sum_limit():
    rows = [(i, C_MAX, "a") for i in range(1, 10)]; rest = MAX - 9 * C_MAX
    b = Box(doc(*rows)); err(b, 2, "add", str(rest + 1), "a"); err(b, 2, "add", str(C_MAX), "a"); ok(b, "added 10\n", "add", str(rest), "b"); ok(b, f"{MAX}\n", "total"); err(b, 2, "add", "1", "a"); ok(b, f"a {9 * C_MAX} 9\nb {rest} 1\n", "report")
    bad_file(doc(*rows, (10, rest + 1, "a")))

def outcome(name):
    try: results[name](); return None
    except Exception as e: return f"{type(e).__name__} {str(e)[:300]}".replace("\n", " ")
# Tests that measure time or make their own load run alone. The others run four at a time.
if os.environ.get("ONLY"): results = {os.environ["ONLY"]: results[os.environ["ONLY"]]}
alone = [n for n in results if "same time" in n or n in ("killed at any moment", "many entries", "reads during writes")]
try:
    with ThreadPoolExecutor(4) as pool: got = dict(zip((rest := [n for n in results if n not in alone]), pool.map(outcome, rest)))
    got.update((n, outcome(n)) for n in alone)
finally: shutil.rmtree(ROOT, ignore_errors=True)
for name in results: print("PASS " + name if got[name] is None else f"FAIL {name} | {got[name]}")
passed = list(got.values()).count(None)
print(f"{passed} of {len(results)} tests passed")
sys.exit(passed != len(results))
