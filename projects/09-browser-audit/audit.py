#!/usr/bin/env python3
"""Compare Blood Browser with Chromium on the 20 pages in pages.txt.

    audit.py build        make the image that holds both browsers
    audit.py run [ID...]  visit pages (Chromium, Blood, Chromium), then score
    audit.py score        compute results.json from the saved files in out/
    audit.py check        the judge: versions, coverage, shares, planted errors

Rules, fixed before the first visit:
- Each visit is a new container with a new profile, so no visit can see another one.
- Wait for the load event (45 s limit), then 5 s, then read document.body.innerText.
  If the load event does not come in time, read the text anyway and record it.
- A word is a run of letters, marks and digits (NFC, upper and lower case differ).
  Scripts without spaces between words (Chinese, Japanese, Thai) give character pairs.
- recall    = words of Chromium run A that are also in the other text / words of run A
  precision = the same common words / words of the other text
  order     = recall for sequences of 3 words. Each count uses multisets.
- Words do not show a difference in white space, so "text" says if the raw texts are identical.
- There is no share if a visit got no page (HTTP status 400 or more, or no connection). The reason is recorded.
"""
import base64, collections, hashlib, inspect, json, os, random, subprocess, sys, time, unicodedata, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent if "__file__" in globals() else Path(".")
OUT = HERE / "out"
IMAGE = "blood-audit-browsers"
RUNS = ("chromium-a", "blood", "chromium-b")
PINS = {
    "blood": "0.1.9",
    "blood_archive_sha256": "a4aca7aed1f77ed6265aa50c7f36ed12b0102c3cbc45577a9b458fac29a42299",
    "playwright": "1.66.1",
}
# Chromium's own sandbox needs user namespaces, and Docker's default seccomp profile blocks them.
# Playwright publishes a profile that permits them. The sandbox also calls chroot, which Docker blocks after
# --cap-drop ALL, so seccomp() adds that call. The kernel still refuses chroot outside the sandbox's own namespace.
# Only the Chromium containers get this profile.
SECCOMP_URL = "https://raw.githubusercontent.com/microsoft/playwright/v1.66.1/utils/docker/seccomp_profile.json"
SECCOMP_SHA256 = "cc3e61cabda6bbc1e53e54d27ba4d55a9d3be829b6dd1a596f4a7b31b1cc7849"


# ---- inside the container ----

def visit(which, url):
    from playwright.sync_api import sync_playwright, Error
    r = {"errors": []}
    with sync_playwright() as p:
        # chromium_sandbox=True keeps Playwright from passing --no-sandbox. The two browsers get the same options.
        path = {"blood": "/usr/local/bin/blood-browser"}.get(which)
        browser = p.chromium.launch(chromium_sandbox=True, executable_path=path)
        page = browser.new_page(viewport={"width": 1280, "height": 720}, locale="en-US")
        scripts = []
        page.on("pageerror", lambda e: scripts.append(str(e)[:200]))
        try:
            answer = page.goto(url, wait_until="load", timeout=45000)
            r["status"] = answer and answer.status
        except Error as e:
            r["errors"].append("goto: " + e.message[:300])
        time.sleep(5)
        for name, js in ("text", "document.body.innerText"), ("title", "document.title"), ("agent", "navigator.userAgent"):
            try:
                r[name] = page.evaluate(js)
            except Error as e:
                r["errors"].append(name + ": " + e.message[:300])
        r["final_url"] = page.url
        r["script_errors"] = scripts
        r["processes"] = processes()
        try:
            r["png"] = base64.b64encode(page.screenshot(timeout=30000)).decode()
        except Error as e:
            r["errors"].append("screenshot: " + e.message[:300])
        print(json.dumps(r), flush=True)
        browser.close()


def processes():
    """How the browser isolates itself: more filters or namespaces than this script means a sandbox."""
    rows = set()
    for d in Path("/proc").glob("[0-9]*"):
        try:
            cmd = (d / "cmdline").read_bytes().replace(b"\0", b" ").split()  # Chromium's children use spaces
            st = dict(l.split(":\t", 1) for l in (d / "status").read_text().splitlines() if ":\t" in l)
        except OSError:
            continue
        kind = next((c[7:].decode() for c in cmd if c.startswith(b"--type=")), "main")
        rows.add((st["Name"], kind, int(st.get("Seccomp_filters", 0)), len(st["NSpid"].split()), b"--no-sandbox" in cmd))
    return sorted(rows)


def compare_pictures():
    import base64, io, json, sys
    from PIL import Image, ImageChops
    a, b = (Image.open(io.BytesIO(base64.b64decode(x))).convert("RGB") for x in json.load(sys.stdin))
    r = {"size": [list(a.size), list(b.size)]}
    if a.size == b.size:
        def differs(x, y):  # 255 where a colour channel differs by more than 32 of 255
            d = ImageChops.difference(x, y).split()
            return ImageChops.lighter(ImageChops.lighter(d[0], d[1]), d[2]).point(lambda v: 255 * (v > 32))
        n = a.width * a.height
        paper = Image.new("RGB", a.size, max(a.getcolors(n))[1])  # the most common colour of picture A
        ink = ImageChops.lighter(differs(a, paper), differs(b, paper))
        bad = differs(a, b)
        ink_n = ink.histogram()[255]
        r["equal"] = round(1 - bad.histogram()[255] / n, 4)
        r["ink_equal"] = round(1 - ImageChops.darker(bad, ink).histogram()[255] / ink_n, 4) if ink_n else None
    print(json.dumps(r))


# ---- on the host ----

def docker(args, stdin=None, limit=60):
    # A script on stdin or -c needs no bind mount. MSYS_NO_PATHCONV keeps Git Bash from changing /paths.
    return subprocess.run(["docker", *args], input=stdin, capture_output=True, timeout=limit,
                          env={**os.environ, "MSYS_NO_PATHCONV": "1"})


def box(name, *command, stdin=None, network="none", chromium=False, limit=60):
    args = ["run", "--rm", "-i", "--init", "--name", name, "--network", network, "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "--read-only", "--tmpfs", "/tmp:size=1g,mode=1777",
            "--shm-size", "512m", "--memory", "3g", "--memory-swap", "3g", "--cpus", "2", "--pids-limit", "512"]
    if chromium:
        args += ["--security-opt", "seccomp=" + str(seccomp())]
    try:
        r = docker([*args, IMAGE, *command], stdin, limit)
    except subprocess.TimeoutExpired:
        docker(["kill", name])  # the timeout stops only the docker client, not the container
        raise
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace")[-600:])
    return r.stdout.decode()


def seccomp():
    f = OUT / "seccomp.json"
    if not f.exists():
        OUT.mkdir(exist_ok=True)
        raw = urllib.request.urlopen(SECCOMP_URL, timeout=30).read()
        if hashlib.sha256(raw).hexdigest() != SECCOMP_SHA256:
            sys.exit("the seccomp profile does not have the pinned SHA-256")
        profile = json.loads(raw)
        profile["syscalls"].append({"names": ["chroot"], "action": "SCMP_ACT_ALLOW"})
        f.write_text(json.dumps(profile))
    return f


def pages():
    rows = [l.split() for l in (HERE / "pages.txt").read_text().splitlines() if l and l[0] != "#"]
    return {i: (kind, url) for i, kind, url in rows}


def build(dockerfile=None):
    # The Dockerfile goes in on stdin, so no file of this folder can enter the image.
    r = docker(["build", "-t" if dockerfile is None else "--output=type=cacheonly", *([IMAGE] if dockerfile is None else []), "-"],
               dockerfile or (HERE / "Dockerfile").read_bytes(), 1800)
    return r.returncode, r.stderr.decode(errors="replace")


def versions():
    code = ("import subprocess as s,json,sys;from playwright.sync_api import sync_playwright as P\n"
            "sh=lambda c:s.run(c,shell=True,capture_output=True,text=True).stdout.strip()\n"
            "with P() as p: v=p.chromium.launch(chromium_sandbox=True).version\n"
            "print(json.dumps(dict(chromium=v,blood=sh('blood-browser --version'),"
            "playwright=sh('playwright --version').split()[-1],"
            "blood_archive_sha256=sh('sha256sum /opt/blood-browser.gz').split()[0],"
            "blood_binary_is_the_archive=sh('gzip -dc /opt/blood-browser.gz | cmp - /usr/local/bin/blood-browser && echo yes')=='yes')))")
    return json.loads(box("blood-audit-versions", "python3", "-c", code, chromium=True))


def run(ids):
    OUT.mkdir(exist_ok=True)
    (OUT / "versions.json").write_text(json.dumps(versions(), indent=1))
    source = Path(__file__).read_bytes()
    for i in ids or pages():
        url = pages()[i][1]
        for name in RUNS:
            chromium = name != "blood"
            try:
                r = json.loads(box("blood-audit-visit", "python3", "-", "visit", "chromium" if chromium else "blood", url,
                                   stdin=source, network="bridge", chromium=chromium, limit=150))
            except (subprocess.TimeoutExpired, RuntimeError, ValueError) as e:
                r = {"errors": ["container: " + (str(e) if isinstance(e, RuntimeError) else type(e).__name__)]}
            stem = OUT / f"{i}.{name}"
            for suffix in ".txt", ".png":
                Path(str(stem) + suffix).unlink(missing_ok=True)
            if r.get("text") is not None:
                Path(str(stem) + ".txt").write_bytes(r.pop("text").encode("utf-8", "replace"))
            if "png" in r:
                Path(str(stem) + ".png").write_bytes(base64.b64decode(r.pop("png")))
            r["date"] = time.strftime("%Y-%m-%d")
            Path(str(stem) + ".json").write_text(json.dumps(r, indent=1))
            print(i, name, r.get("status"), r["errors"], flush=True)
        shots = [OUT / f"{i}.{name}.png" for name in RUNS]
        for other in 1, 2:
            f = OUT / f"{i}.picture-{RUNS[other]}.json"
            f.unlink(missing_ok=True)
            if shots[0].exists() and shots[other].exists():
                data = json.dumps([base64.b64encode(shots[k].read_bytes()).decode() for k in (0, other)]).encode()
                code = inspect.getsource(compare_pictures) + "\ncompare_pictures()"
                f.write_text(box("blood-audit-picture", "python3", "-c", code, stdin=data))


# ---- the metric ----

UNSPACED = ("CJK", "HIRAGANA", "KATAKANA", "THAI", "LAO", "KHMER", "MYANMAR")

def words(text):
    out, run, kind = [], "", None
    for ch in unicodedata.normalize("NFC", text) + " ":
        k = None
        if ch.isascii():
            k = "word" if ch.isalnum() else None
        elif unicodedata.category(ch)[0] in "LMN":
            k = "pairs" if unicodedata.name(ch, "").startswith(UNSPACED) else "word"
        if k != kind:
            if kind == "word" or len(run) == 1:
                out.append(run)
            elif kind == "pairs":
                out += [run[j:j + 2] for j in range(len(run) - 1)]
            run, kind = "", k
        if k:
            run += ch
    return out


def share(reference, other):
    a, b = words(reference), words(other)
    common = lambda x, y: sum((collections.Counter(x) & collections.Counter(y)).values())
    three = lambda w: list(zip(w, w[1:], w[2:]))
    part = lambda n, d: round(n / d, 4) if d else None  # 0 of 0 is not a share
    return {"recall": part(common(a, b), len(a)), "precision": part(common(a, b), len(b)),
            "order": part(common(three(a), three(b)), len(three(a)))}


def read(i, name):
    f = OUT / f"{i}.{name}.txt"
    return f.read_bytes().decode() if f.exists() else None


def score_page(i):
    kind, url = pages()[i]
    row, got_page = {"id": i, "kind": kind, "url": url, "visits": {}, "reasons": []}, {}
    for name in RUNS:
        f = OUT / f"{i}.{name}.json"
        meta = json.loads(f.read_text()) if f.exists() else {"errors": ["no visit"]}
        text = read(i, name)
        row["visits"][name] = {"status": meta.get("status"), "date": meta.get("date"),
                               "words": None if text is None else len(words(text)), "script_errors": len(meta.get("script_errors", []))}
        if meta.get("final_url") not in (url, None):
            row["visits"][name]["final_url"] = meta["final_url"]
        row["reasons"] += [f"{name}: {e.splitlines()[0]}" for e in meta["errors"]]
        if (meta.get("status") or 200) >= 400:
            row["reasons"].append(f"{name}: HTTP status {meta['status']}")
        got_page[name] = text is not None and (meta.get("status") or 200) < 400 and "net::ERR" not in str(meta["errors"])
    a = read(i, "chromium-a")
    for key, name in ("blood", "blood"), ("baseline", "chromium-b"):
        both = got_page["chromium-a"] and got_page[name]
        row[key] = share(a, read(i, name)) if both else None
        if both and name == "blood":
            b = read(i, name)
            row["text"] = "identical" if a == b else "white space" if a.split() == b.split() else "characters"
        f = OUT / f"{i}.picture-{name}.json"
        row[key + "_picture"] = json.loads(f.read_text()) if both and f.exists() else None
    return row


def score():
    first = json.loads((OUT / "example.blood.json").read_text()), json.loads((OUT / "example.chromium-a.json").read_text())
    return {"versions": json.loads((OUT / "versions.json").read_text()),
            "user_agents": {"blood": first[0].get("agent"), "chromium": first[1].get("agent")},
            "pages": [score_page(i) for i in pages()]}


def table(result):
    pct = lambda d, k: "    -" if not d or d.get(k) is None else f"{100 * d[k]:5.1f}"
    print("Percent.      words of  Blood against Chromium A         Chromium B against A")
    print("page          Chrom. A  recall  prec. order pixels   ink  recall  prec. order pixels   ink  raw text of Blood")
    for r in result["pages"]:
        cells = "  ".join(" ".join([pct(r[k], "recall"), " " + pct(r[k], "precision"), pct(r[k], "order"),
                                    " " + pct(r[k + "_picture"], "equal"), pct(r[k + "_picture"], "ink_equal")]) for k in ("blood", "baseline"))
        print(f"{r['id']:14}{r['visits']['chromium-a']['words'] or 0:8}   {cells}  {r.get('text') or '; '.join(r['reasons'])}")


# ---- the judge ----

def check():
    failed = 0
    def test(ok, what):
        nonlocal failed
        failed += not ok
        print("PASS" if ok else "FAIL", what, flush=True)

    now, saved = versions(), json.loads((HERE / "results.json").read_text())
    test(all(now[k] == v or k == "blood" and v in now[k] for k, v in PINS.items()) and now["blood_binary_is_the_archive"],
         "the image holds the pinned versions, and the Blood binary comes from the archive with the pinned SHA-256")
    test(now == saved["versions"], "results.json was made with the same versions: " + json.dumps(now))
    good = (HERE / "Dockerfile").read_bytes()
    code, log = build(good.replace(PINS["blood_archive_sha256"].encode(), b"0" * 64))
    test(code != 0 and "digest mismatch" in log, "planted error: the build stops if the SHA-256 of the archive is wrong")

    test(len(pages()) == 20, "pages.txt has 20 pages")
    def covered(row):
        return bool(row["reasons"] or all(row[k] and row[k]["recall"] is not None for k in ("blood", "baseline")))
    fresh = [score_page(i) for i in pages()]
    test([r["id"] for r in saved["pages"]] == list(pages()) and all(map(covered, saved["pages"])),
         "each page has a result or a recorded reason")
    def agent(i, name):
        return json.loads((OUT / f"{i}.{name}.json").read_text()).get("agent", "")
    test(all(("blood-browser/" in agent(i, n)) == (n == "blood") for i in pages() for n in RUNS if read(i, n)),
         "each saved text comes from the right browser (its user agent)")
    def sandboxed(i, name):  # more process namespaces and seccomp filters than the python3 process of the visit
        rows = json.loads((OUT / f"{i}.{name}.json").read_text()).get("processes", [])
        python = max(x[2] for x in rows if x[0] == "python3")
        return not any(x[4] for x in rows) and any(x[2] > python and x[3] > 1 for x in rows)
    test(all(sandboxed(i, n) for i in pages() for n in RUNS if n != "blood" and read(i, n)),
         "Chromium's own sandbox was on in each Chromium visit")
    test(not any(sandboxed(i, "blood") for i in pages() if read(i, "blood")), "the same test finds no sandbox of its own in Blood")
    test(not covered({**fresh[0], "blood": None, "reasons": []}), "planted error: a page with no result and no reason is found")
    test(fresh == saved["pages"], "results.json agrees with the shares computed again from the saved texts")
    wrong = json.loads(json.dumps(saved["pages"]))
    wrong[0]["blood"]["recall"] -= 0.01
    test(fresh != wrong, "planted error: a changed share in results.json is found")

    # The metric, on the longest saved Chromium text of each script type.
    rng = random.Random(9)
    print("seed 9")
    for i in "postgres", "wiki-ja", "wiki-ar":
        text = read(i, "chromium-a")
        s = share(text, text)
        test(s == {"recall": 1, "precision": 1, "order": 1}, f"{i}: identical texts give 100 %")
        lines = [l for l in text.split("\n") if words(l)]
        gone = set(rng.sample(range(len(lines)), round(0.3 * len(lines))))
        kept, n = [l for j, l in enumerate(lines) if j not in gone], len(words(text))
        expect = 1 - sum(len(words(lines[j])) for j in gone) / n
        s = share(text, "\n".join(kept))
        test(abs(s["recall"] - expect) < 0.0002 and s["precision"] == 1,
             f"{i}: 30 % of the lines removed gives recall {s['recall']:.2%}, expected {expect:.2%}")
        s = share(text, "")
        test(s["recall"] == 0 and s["precision"] is None, f"{i}: an empty text gives recall 0")
        s = share(text, "403 Forbidden. Access denied. Check that you are a human, then try again.")
        test(s["recall"] < 0.02, f"{i}: an error page gives recall {s['recall']:.2%}")
        s = share(text, text + "\n" + text)
        test(s["recall"] == 1 and s["precision"] == 0.5, f"{i}: the text two times gives recall 100 %, precision 50 %")
        mixed = words(text)
        rng.shuffle(mixed)
        s = share(" ".join(words(text)), " ".join(mixed))
        test(s["recall"] == 1 and s["order"] < 0.05, f"{i}: shuffled words give recall 100 %, order {s['order']:.2%}")
    print()
    table({"pages": fresh})
    return failed


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    command, rest = sys.argv[1] if len(sys.argv) > 1 else "", sys.argv[2:]
    if command == "visit":
        visit(*rest)
    elif command == "build":
        code, log = build()
        print(log[-2000:])
        sys.exit(code)
    elif command in ("run", "score"):
        if command == "run":
            run(rest)
        result = score()
        (HERE / "results.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
        table(result)
    elif command == "check":
        sys.exit(1 if check() else 0)
    else:
        sys.exit(__doc__)
