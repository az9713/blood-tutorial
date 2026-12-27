#!/usr/bin/env python3
"""A correct program for SPEC.md. It exists only to test hidden_tests.py: it must pass, and each mistake that check.sh plants must fail."""
import fcntl, json, os, re, sys
MAX, ID_MAX, C_MAX = 2**63 - 1, 2**53 - 1, 10**18

class Stop(Exception): pass
def number(s, top):
    if not re.fullmatch(r"[1-9][0-9]*", s, re.ASCII) or int(s) > top: raise Stop(2, f"bad number: {s!r}")
    return int(s)
def tag(s):
    if not re.fullmatch(r"[a-z0-9-]{1,32}", s): raise Stop(2, f"bad tag: {s!r}")
    return s
def valid(d):
    if type(d) is not dict or set(d) != {"next_id", "entries"} or type(d["next_id"]) is not int or type(d["entries"]) is not list: return False
    last = 0
    for e in d["entries"]:
        if type(e) is not dict or set(e) != {"id", "cents", "tag"} or type(e["id"]) is not int or type(e["cents"]) is not int or type(e["tag"]) is not str: return False
        if e["id"] <= last or not 1 <= e["cents"] <= C_MAX or not re.fullmatch(r"[a-z0-9-]{1,32}", e["tag"]): return False
        last = e["id"]
    return last < d["next_id"] <= ID_MAX and sum(e["cents"] for e in d["entries"]) <= MAX
def load(path):
    try: raw = open(path, "rb").read()
    except FileNotFoundError: return {"next_id": 1, "entries": []}
    try: d = json.loads(raw.decode("utf-8"))
    except ValueError: raise Stop(3, "the file is not JSON")
    if not valid(d): raise Stop(3, "the file is not a ledger")
    return d
def change(path, edit):
    with open(path + ".lock", "a") if not os.path.isdir(path) else open(path) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        d = load(path); out = edit(d)
        with open(path + ".tmp", "w") as f: json.dump(d, f); f.flush(); os.fsync(f.fileno())
        os.replace(path + ".tmp", path)
    return out
def main(a):
    path = os.environ.get("LEDGER_FILE", "ledger.json")
    match a:
        case ["add", c, t]:
            c, t = number(c, C_MAX), tag(t)
            def edit(d):
                i = d["next_id"]
                if i + 1 > ID_MAX or sum(e["cents"] for e in d["entries"]) + c > MAX: raise Stop(2, "the ledger is full")
                d["entries"].append({"id": i, "cents": c, "tag": t}); d["next_id"] = i + 1
                return [f"added {i}"]
            return change(path, edit)
        case ["remove", i]:
            i = number(i, ID_MAX)
            def edit(d):
                keep = [e for e in d["entries"] if e["id"] != i]
                if len(keep) == len(d["entries"]): raise Stop(2, "no such id")
                d["entries"] = keep
                return [f"removed {i}"]
            return change(path, edit)
        case ["list"]: return [f"{e['id']} {e['cents']} {e['tag']}" for e in load(path)["entries"]]
        case ["total"]: return [str(sum(e["cents"] for e in load(path)["entries"]))]
        case ["total", t]:
            tag(t)
            return [str(sum(e["cents"] for e in load(path)["entries"] if e["tag"] == t))]
        case ["report"]:
            sums = {}
            for e in load(path)["entries"]: s, n = sums.get(e["tag"], (0, 0)); sums[e["tag"]] = s + e["cents"], n + 1
            return [f"{t} {s} {n}" for t, (s, n) in sorted(sums.items(), key=lambda x: (-x[1][0], x[0]))]
        case ["split", c, p]:
            q, r = divmod(number(c, C_MAX), number(p, 1000))
            return [" ".join([str(q + 1)] * r + [str(q)] * (int(p) - r))]
    raise Stop(2, "usage: ledger add|remove|list|total|report|split")
try:
    out = "".join(line + "\n" for line in main(sys.argv[1:])); sys.stdout.write(out)
except Stop as e: print("error:", e.args[1], file=sys.stderr); sys.exit(e.args[0])
except OSError as e: print("error:", e, file=sys.stderr); sys.exit(4)
