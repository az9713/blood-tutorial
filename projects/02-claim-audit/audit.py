#!/usr/bin/env python3
"""Test the public claims about Blood on this computer. Run in WSL after `. ~/blood-tools/env.sh`.

Output: results.json, then one PASS or FAIL line for each rule at the end of this file. Speeds have no pass rule.
Usage: python3 audit.py [safety|loop|grep] ...   (no argument: all three)
"""
import json, os, random, re, shutil, statistics as st, subprocess as sp, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = Path.home() / "blood-tools"
WORK = Path(tempfile.mkdtemp(prefix="blood-audit-"))


def sh(cmd, cwd, **kw):
    r = sp.run(cmd, cwd=cwd, shell=isinstance(cmd, str), capture_output=True, text=True, **kw)
    return r.returncode, r.stdout + r.stderr


def package(name, files):
    d = WORK / name
    for path, text in files.items():
        (d / path).parent.mkdir(parents=True, exist_ok=True)
        (d / path).write_text(text)
    return d


# ---------- safety: what a passing check does not prove ----------

ALIAS = """namespace repro

fn add(mut v: Vec<u64>) -> u64 {
    v.push(7)
    v.len()
}

fn length(v: Vec<u64>, _added: u64) -> u64 { v.len() }

test "a later argument does not change an earlier argument" {
    let v: Vec<u64> = []
    assert length(v, add(mut v)) == 0
}
"""


def issue_917():
    d = package("i917", {"package.blood": 'Package { name: "repro" }\n', "main.blood": ALIAS})
    check, _ = sh("blood check", d)
    test, out = sh("blood test", d)
    got = re.search(r"^\s*\d+ != \d+", out, re.M)
    return {"check_accepts": check == 0, "wrong_result": test != 0, "detail": got and got.group().strip()}


def caps():
    ws = 'Workspace { members: ["app", "lib"] }\n'
    app = 'Package {\n    name: "app"\n    deps: [Dep { name: "lib", caps: [] }]\n}\n'
    lib = 'Package {\n    name: "lib"\n    caps: []\n}\n'
    main = "namespace app\n\npub fn main() -> u8 %s{ lib.add(1, 2).to_u8() }\n"
    hidden = 'namespace lib\n\npub fn add(a: u64, b: u64) -> u64 {\n    let _ = provide { std.sys.SystemEnv } { std.sys.Env.var("HOME") }\n    a + b\n}\n'
    honest = 'namespace lib\n\npub fn add(a: u64, b: u64) -> u64 needs { std.sys.Env } {\n    let _ = std.sys.Env.var("HOME")\n    a + b\n}\n'
    out = {}
    for name, body, needs in [("library_hides_access", hidden, ""), ("caller_forgets_needs", honest, ""),
                              ("caller_passes_access_to_caps_empty", honest, "needs { std.sys.Env } ")]:
        d = package("caps-" + name, {"workspace.blood": ws, "app/package.blood": app, "lib/package.blood": lib,
                                     "app/main.blood": main % needs, "lib/lib.blood": body})
        code, text = sh("blood check", d)
        out[name] = "accepted" if code == 0 else "refused"
    return out


def parallel_calls(remove_lock, rounds=50):
    """Start 20 calls at the same time with one approval. Count the rounds in which more than one call may run."""
    d = WORK / f"gate-{remove_lock}"
    shutil.copytree(HERE.parent / "03-approval-gate", d, ignore=shutil.ignore_patterns("out"))
    p = d / "hook/main.blood"
    text = p.read_text()
    if remove_lock:
        cut = re.sub(r"^    (let lock = .*|defer std\.sys\.Fs\.Lock\.release.*)\n", "", text, flags=re.M)
        assert text.count("\n") - cut.count("\n") == 4
        p.write_text(cut)
    code, out = sh("blood test", d)
    b, _ = sh("blood build hook.main -o gate-hook", d)
    assert b == 0
    call = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push"}})
    env = dict(os.environ, GATE_FILE=str(d / "g.json"))
    run = lambda _: sp.run([d / "gate-hook"], input=call, capture_output=True, text=True, env=env).stdout
    extra = none = 0
    with ThreadPoolExecutor(20) as pool:
        for _ in range(rounds):
            (d / "g.json").write_text('{"approval":"git push"}')
            n = sum('"allow"' in o for o in pool.map(run, range(20)))
            extra += n > 1
            none += n == 0
    return {"tests_pass": code == 0, "summary": out.strip().splitlines()[-1], "rounds": rounds,
            "rounds_with_more_than_one_run": extra, "rounds_with_no_run": none}


# ---------- loop: check, test and build time after a one-line edit ----------

def loop(files=40, per_file=50, runs=7):
    src = {"package.blood": 'Package {\n    name: "big"\n    entry: "big.main"\n}\n'}
    for f in range(files):
        body = ["namespace big\n"]
        for i in range(per_file):
            n = f * per_file + i
            prev = f"f{n - 1}(x)" if n % 10 else "x"
            body.append(f"pub fn f{n}(x: u64) -> u64 {{\n    let y = {prev} % 1000\n    if y > {n % 97} {{ y - {n % 97} }} else {{ y + {n % 89} }}\n}}\n")
        body.append(f'test "file {f}" {{\n    assert f{f * per_file + 9}(5) < 2000\n}}\n')
        src[f"m{f}.blood"] = "\n".join(body)
    src["main.blood"] = "namespace big\n\npub fn main() -> u8 {\n    let sum = 0\n" + "".join(
        f"    sum += f{k}(3)\n" for k in range(9, files * per_file, 10)) + "    (sum % 200).to_u8()\n}\n"
    d = package("loop", src)
    lines = sum(t.count("\n") for t in src.values())
    leaf = d / "m0.blood"
    base = leaf.read_text()

    def timed(cmd, ok=(0,)):
        t = time.perf_counter()
        code, out = sh(cmd, d)
        dt = (time.perf_counter() - t) * 1000
        assert code in ok, out[-2000:]
        return dt, out

    cold = timed("blood check")[0]
    first = timed("blood test")[1].strip().splitlines()[-1]
    again = timed("blood test")[1].strip().splitlines()[-1]
    for c in ("blood build --dev -o big-dev", "blood build -o big-rel"):
        timed(c)
    cmds = {"check": "blood check", "test": "blood test", "build --dev": "blood build --dev -o big-dev", "build": "blood build -o big-rel"}
    t = {k: [] for k in cmds}
    edited = ""
    for r in range(runs):
        for i, (k, c) in enumerate(cmds.items()):  # a new edit before each command, so nothing is reused by accident
            leaf.write_text(base.replace("y + 0 }", f"y + {1 + r * 4 + i} }}", 1))
            ms, out = timed(c)
            t[k].append(ms)
            if k == "test":
                edited = out.strip().splitlines()[-1]
    return {"lines": lines, "functions": files * per_file, "cold_check_ms": round(cold), "first_test": first,
            "test_again_no_edit": again, "test_after_edit": edited, "runs": runs,
            "after_one_line_edit_ms": {k: {"median": round(st.median(v)), "min": round(min(v)), "max": round(max(v))} for k, v in t.items()}}


# ---------- grep: the ripgrep claim, with more patterns and a newer ripgrep ----------

def corpus():
    """The same line format as the corpus of the Blood project (apps/bdev/bench/cli/corpus.blood)."""
    rng = random.Random(1)
    p = WORK / "log50m.txt"
    words = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu".split()
    with p.open("w") as f:
        for i in range(500_000):
            r = rng.getrandbits(32)
            level = ["ERROR", "WARN", "DEBUG"][r % 20] if r % 20 < 3 else "INFO"
            f.write(f"2026-12-10T12:{i // 60 % 60:02}:{i % 60:02}Z level={level} svc=svc-{r % 32:02} host=node-{r % 128:03} "
                    f"req={i:07} ms={r % 900 + 1:03} trace={r:08x} msg={words[r % 12]}{' NEEDLE_A' if i % 997 == 0 else ''}\n")
    return p


def grep(runs=10):
    log = corpus()
    tools = {"bgrep": str(TOOLS / "bgrep"), "rg 14.1.0": str(TOOLS / "rg/usr/bin/rg"), "rg 16.0.0": str(TOOLS / "rg-new/rg")}
    cases = {"site pattern": "svc-(0[0-9]|1[0-5]).*ms=[89][0-9]{2}", "literal ERROR": "ERROR", "two words": "ERROR|DEBUG",
             "ignore case": "(?i)error", "no literal": "[a-f]{4}[0-9]{4} ", "rare number": "trace=7777[0-9a-f]+"}
    res = {}
    for name, pat in cases.items():
        cmd = {k: ["taskset", "-c", "2", v, "-j1", pat, str(log)] for k, v in tools.items()}
        outs = {k: sp.run(c, capture_output=True).stdout for k, c in cmd.items()}
        same = len(set(outs.values())) == 1
        t = {k: [] for k in cmd}
        for r in range(runs + 1):
            for k in (list(cmd) if r % 2 else list(cmd)[::-1]):
                s = time.perf_counter()
                sp.run(cmd[k], stdout=sp.PIPE)
                if r:
                    t[k].append((time.perf_counter() - s) * 1000)
        m = {k: round(st.median(v), 1) for k, v in t.items()}
        res[name] = {"pattern": pat, "same_output": same, "lines": outs["bgrep"].count(b"\n"), "median_ms": m,
                     "range_ms": {k: [round(min(v), 1), round(max(v), 1)] for k, v in t.items()},
                     "speedup_vs_14": round(m["rg 14.1.0"] / m["bgrep"], 2), "speedup_vs_16": round(m["rg 16.0.0"] / m["bgrep"], 2)}
    return {"corpus_mb": round(log.stat().st_size / 1e6, 1), "threads": 1, "runs": runs, "cases": res}


if __name__ == "__main__":
    want = sys.argv[1:] or ["safety", "loop", "grep"]
    out = HERE / "results.json"
    data = json.loads(out.read_text()) if out.exists() else {}
    data["version"] = sh("blood --version", WORK)[1].strip()
    try:
        if "safety" in want:
            data["issue_917"], data["caps"] = issue_917(), caps()
            data["gate_with_lock"], data["gate_without_lock"] = parallel_calls(False), parallel_calls(True)
        if "loop" in want:
            data["loop"] = loop()
        if "grep" in want:
            data["grep"] = grep()
    finally:
        shutil.rmtree(WORK)
    out.write_text(json.dumps(data, indent=1) + "\n")
    print(json.dumps(data, indent=1))

    # The judge. The race without the lock depends on timing, so its count is a result, not a pass rule.
    rules = {
        "issue 917: check accepts it and the result is wrong": ("issue_917", lambda r: r["check_accepts"] and r["wrong_result"]),
        "caps: refused, refused, accepted": ("caps", lambda r: list(r.values()) == ["refused", "refused", "accepted"]),
        "gate with lock: exactly one run in each round": ("gate_with_lock", lambda r: r["tests_pass"] and r["rounds_with_more_than_one_run"] + r["rounds_with_no_run"] == 0),
        "cache: a one-line edit runs fewer tests": ("loop", lambda r: "executed=40" not in r["test_after_edit"] and "failed=0" in r["test_after_edit"]),
        "grep: all tools print the same lines": ("grep", lambda r: all(c["same_output"] and c["lines"] for c in r["cases"].values())),
    }
    bad = 0
    for name, (key, rule) in rules.items():
        ok = key in data and rule(data[key])
        bad += not ok
        print("PASS" if ok else "FAIL", name)
    sys.exit(bad > 0)
