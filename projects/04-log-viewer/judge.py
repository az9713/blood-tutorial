"""The judge: type into the real program in a real terminal (tmux) and compare the screen with `grep -E`.
Use: judge.py PROGRAM SEED screen|big    The expected lines and counts come only from grep."""
import os, random, subprocess, sys, tempfile, time, unicodedata
PROGRAM, SEED, PART = os.path.abspath(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
COLS, ROWS = 80, 24
PAGE = ROWS - 2  # The last two rows are the count and the filter.
# C.utf8: one UTF-8 character is one character for `.` and [...]. -a: a bad byte or an escape code does not make the file "binary".
ENV = {"LC_ALL": "C.utf8", "PATH": os.environ["PATH"], "TERM": "xterm-256color"}

# This list was written before the first run. Do not remove a filter that disagrees.
FILTERS = [
    "ERROR", "[[:upper:]]{5} [^u]", "WARN|FATAL", "user=(alice|bob)", "[0-9]{4}ms", "^2026-03-0[1-3]", "ms$", "^$",
    "t.m.out", "(na){2,}", r"10\.0\.0\.[0-9]+", r"\[worker-[13]\]", "no such text", ".*", "café", "^.*日本.",
    "https?://[^/]+/$", r"C:\\(Users|Temp)\\", "^.{90,}$", "^(the )?last line$",
]
# grep reads an incomplete repetition as plain text. pkg/regex refuses it. Only these typed prefixes can differ.
REFUSED_PREFIXES = {"[[:upper:]]{", "[[:upper:]]{5", "[0-9]{", "[0-9]{4", "(na){", "(na){2", "(na){2,", "^.{", "^.{9", "^.{90", "^.{90,"}
# Complete filters that are known to differ. The judge shows them; it does not count them as a pass.
DIFFERENT = [r"\w", r"\bin\b", r"\<ERROR", r"(na)\1", "x{,2}", "x**", "*x", "[[:digit:]] 😀", "[[:punct:]]$", "[à-ÿ]", "[[=E=]]RR"]


def make_log(path, size):
    r = random.Random(SEED)
    level, user = ["INFO"] * 12 + ["WARN", "WARN", "ERROR", "FATAL"], ["alice", "bob", "carol", "zoë"]
    with open(path, "wb") as f:
        while f.tell() < size:
            t = f"2026-{r.randint(1, 12):02}-{r.randint(1, 28):02} {r.randint(0, 23):02}:{r.randint(0, 59):02} "
            t += f"{r.choice(level)} [worker-{r.randint(1, 9)}] user={r.choice(user)} "
            t += r.choice(["request done", "timeout", "connection reset by 10.0.0.%d" % r.randint(1, 255), "xx retry banana"])
            t += f" in {r.randint(1, 3000)}ms"
            k = r.randint(0, 99)  # some lines are special
            if k == 0: t = ""
            elif k == 1: t += " \x1b[2J\x1b[31mred\x1b[0m \x1b]0;bad title\x07 \r\t\x7f \x9b5n \u202e"
            elif k == 2: t += " open C:\\" + r.choice(["Users", "Temp", "Data"]) + "\\log.txt"
            elif k == 3: t = "café au lait " + "é" * r.randint(1, 90)
            elif k == 4: t = "x" * r.randint(0, 3) + "日本語" * r.randint(1, 20)
            elif k == 5: t += " GET http" + r.choice(["", "s"]) + "://example.org/" + r.choice(["", "a"])
            elif k == 6: t = "x" * r.choice([79, 80, 81, 200])
            elif k == 7: t = "  number ٣ 😀 "
            f.write(t.encode() + (b" \xff\xe6\x97 bad" if k == 8 else b"") + b"\n")
        f.write(b"the last line")  # no newline at the end


def grep(pattern, *options):
    p = subprocess.run(["grep", "-aE", *options, "-e", pattern, LOG], capture_output=True, env=ENV)
    return None if p.returncode > 1 else p.stdout


def lines_of(out):
    return out.split(b"\n")[:-1]  # grep adds a newline to the last line of the file


def visible(raw):
    """The display rule: bad UTF-8 is U+FFFD, controls are text, and `tui` cuts a line of more
    than 80 cells: at most 79 cells with no space at the end, then `…`."""
    out = ""
    for c in raw.decode(errors="replace"):
        n = ord(c)
        if c in "\\\n\t\r\x1b": out += {"\\": "\\\\", "\n": "\\n", "\t": "\\t", "\r": "\\r", "\x1b": "\\e"}[c]
        elif n < 32 or n == 127: out += f"\\x{n:02x}"
        elif 128 <= n < 160 or n in (0x61C, 0x200E, 0x200F) or 0x2028 <= n <= 0x202E or 0x2066 <= n <= 0x2069: out += f"\\u{{{n:04x}}}"
        else: out += c
    cells = lambda s: sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)
    if cells(out) > COLS:
        while cells(out) > COLS - 1: out = out[:-1]
        out = out.rstrip(" ") + "…"
    return out.rstrip()  # tmux does not report spaces at the end of a row


def page(lines, top):
    rows = [visible(x) for x in lines[top:top + PAGE]]
    return rows + [""] * (PAGE - len(rows))


class Terminal:
    def __init__(self, name):
        self.t = ["tmux", "-L", f"logview-{os.getpid()}-{name}", "-f", "/dev/null", "-u"]
        self.start = time.monotonic()
        self.run("new-session", "-d", "-x", str(COLS), "-y", str(ROWS), f"'{PROGRAM}' '{LOG}'; echo exit $?; exec sleep 600")

    def run(self, *a):
        return subprocess.run(self.t + list(a), capture_output=True, env=ENV, check=True).stdout.decode()

    def type(self, text):
        self.start = time.monotonic(); self.run("send-keys", "-l", "--", text)

    def key(self, key, times=1):
        self.start = time.monotonic(); self.run("send-keys", "-N", str(times), key)

    def screen(self):
        return [x.rstrip() for x in self.run("capture-pane", "-p").split("\n")[:ROWS]]

    def wait(self, good, seconds=5):
        """Wait until the screen is right and stays right. Return (seconds, "") or (None, the difference)."""
        while True:
            s, now = self.screen(), time.monotonic() - self.start
            if good(s) and good(self.screen()): return now, ""
            if now > seconds: return None, s

    def expect(self, rows, seconds=5):
        t, s = self.wait(lambda s: s == rows, seconds)
        if t is None:
            i = next(i for i in range(ROWS) if s[i] != rows[i])
            return None, f"row {i + 1}: expected {rows[i]!r}, the screen has {s[i]!r}"
        return t, ""

    def close(self):
        self.run("kill-server")  # only the server of this socket


bad = 0
def say(problem, text):
    global bad
    bad |= bool(problem)
    print(f"FAIL {text}: {problem}" if problem else f"PASS {text}", flush=True)


def full(pattern, lines, top=0):
    return page(lines, top) + [f"{len(lines)} matches", f"/{pattern}/"]


def check_filter(term, pattern):
    """Type one character at a time, page through the result, then remove one character at a time."""
    good, steps, invalid, refused = lines_of(grep("")), 0, 0, []
    def step(typed):
        nonlocal good, steps, invalid
        out = grep(typed)
        if out is None or typed in REFUSED_PREFIXES:
            if out is None: invalid += 1
            else: refused.append(typed)
            # The last good result stays. (After Backspace the screen is on page 1 or on the page that was there.)
            t, s = term.wait(lambda s: s[-1] == f"/{typed}/" and s[:PAGE] == page(good, 0)
                             and s[-2].startswith(f"{len(good)} matches of the last good filter. Error: "))
            return None if t is not None else f"{typed!r} is invalid, the screen has {s[-2:]}"
        good, steps = lines_of(out), steps + 1
        assert int(grep(typed, "-c")) == len(good)
        problem = term.expect(full(typed, good))[1]
        return problem and f"after the keys {typed!r}: {problem}"
    for i in range(1, len(pattern) + 1):
        term.type(pattern[i - 1])
        if problem := step(pattern[:i]): return problem, ""
    n, last = len(good), max(0, len(good) - PAGE)
    pages = max(1, -(-n // PAGE))
    if pages <= 12:
        for k in range(1, pages + 1):  # one more than necessary: the last page must stay
            term.key("NPage")
            if problem := term.expect(full(pattern, good, min(k * PAGE, last)))[1]: return f"page {k + 1}: {problem}", ""
    else:
        term.key("NPage", pages)
        if problem := term.expect(full(pattern, good, last))[1]: return f"last page: {problem}", ""
    term.key("PPage", pages)
    if problem := term.expect(full(pattern, good))[1]: return f"back to page 1: {problem}", ""
    for i in range(len(pattern) - 1, -1, -1):
        term.key("BSpace")
        if problem := step(pattern[:i]): return f"Backspace: {problem}", ""
    note = f"{n} lines, {'all' if pages <= 12 else 'first and last of'} {pages} pages; {steps} typed or deleted steps equal grep"
    if invalid: note += f"; {invalid} steps invalid in both"
    if refused: note += f"; {len(refused)} steps refused only by pkg/regex: {' '.join(sorted(set(refused)))}"
    return "", note


def screen_part():
    make_log(LOG, 200_000)
    term = Terminal("screen")
    everything = lines_of(grep(""))
    say(term.expect(full("", everything))[1], f"the first {PAGE} of {len(everything)} lines")
    for i, pattern in enumerate(FILTERS):
        problem, note = check_filter(term, pattern)
        say(problem, f"filter {i + 1:2} {pattern}  {note}")
        if problem: term.close(); return
    problem, top = "", 0
    for key, times, move in [("Down", 1, 1), ("Down", 30, 30), ("Up", 1, -1), ("NPage", 1, PAGE), ("PPage", 1, -PAGE), ("Up", 40, -40), ("Down", 5000, 5000), ("Up", 1, -1)]:
        top = min(max(top + move, 0), len(everything) - PAGE)
        term.key(key, times)
        problem = problem or term.expect(full("", everything, top))[1] and f"after {key}"
    say(problem, "Up, Down, Page Up and Page Down stop at both ends")
    for pattern in DIFFERENT:
        out = grep(pattern)
        term.type(pattern)
        s = term.wait(lambda s: s[-1] == f"/{pattern}/")[1] or term.screen()
        g = "an error" if out is None else f"{len(lines_of(out))} lines"
        mine = "refused:" + s[-2].split("Error:")[1] if "Error:" in s[-2] else s[-2].replace("matches", "lines")
        print(f"{'AGREES ' if mine == g else 'DIFFERS'} {pattern}  grep: {g}; logview: {mine}")
        term.key("BSpace", len(pattern))
        term.expect(full("", everything))
    for key in ["Escape", "C-c"]:
        term.key(key)
        t, s = term.wait(lambda s: "exit 0" in s)
        say("" if t is not None else f"the screen has {s}", f"{key} stops the program with exit status 0")
        term.close()
        if key == "Escape": term = Terminal("keys"); term.expect(full("", everything))


def big_part():
    make_log(LOG, 50_000_000)
    def look(pattern):
        # The same comparison as above, for the first page and the count.
        rows = page(lines_of(grep(pattern, "-m", str(PAGE))), 0) + [f"{int(grep(pattern, '-c'))} matches", f"/{pattern}/"]
        return lambda: term.expect(rows, 20)
    # Compute the expected rows before the key, so that the time is only the time of the program and of tmux.
    first = look("")
    term = Terminal("big")
    t, problem = first()
    print(f"  log: {os.path.getsize(LOG)} bytes, {int(grep('', '-c'))} lines")
    say(problem, "50 MB log: open" + (f" and show the first page in {t:.2f} s" if t else ""))
    for pattern in FILTERS:
        term.type(pattern[:-1])
        before = term.wait(lambda s: s[-1] == f"/{pattern[:-1]}/", 60)[0]
        then = look(pattern)
        term.type(pattern[-1])
        t, problem = then()
        if t and t > 2: problem = f"{t:.2f} s is more than 2 s"
        term.key("BSpace", len(pattern))
        after = term.wait(lambda s: s[-1] == "//", 60)[0]
        # If all the keys together take 2 s or less, then each key takes 2 s or less.
        if not problem and not (before and after and max(before, after) <= 2): problem = f"all the other keys take {before} s, all the Backspace keys {after} s"
        say(problem, f"50 MB log: the last key of {pattern}" + (f" takes {t:.2f} s" if t else "") + (f"; the {len(pattern) - 1} keys before it {before:.2f} s; {len(pattern)} Backspace keys {after:.2f} s" if before and after else ""))
    term.close()


with tempfile.TemporaryDirectory() as d:
    LOG = d + "/test.log"
    ENV["TMUX_TMPDIR"] = d  # the socket of tmux goes away with the folder
    {"screen": screen_part, "big": big_part}[PART]()
sys.exit(bad)
