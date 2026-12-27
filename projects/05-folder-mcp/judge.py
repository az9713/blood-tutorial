"""Send raw JSON-RPC to the server and compare each answer with the files that this script made.

usage: judge.py SERVER
Raw JSON-RPC is necessary: a command line argument cannot contain a NUL byte, so the Inspector cannot send one.
"""
import hashlib, json, os, select, socket, stat, subprocess, sys, tempfile, time

SECRET = "SECRET-7f3a-outside-the-folder"
server = sys.argv[1]
bad = 0


def say(ok, text):
    global bad
    bad += not ok
    print(("PASS " if ok else "FAIL ") + text)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())


class Client:
    def __init__(self, root, err):
        self.p = subprocess.Popen([server, root], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err)
        self.buf, self.n = b"", 0
        self.ask("initialize", {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "judge", "version": "1"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def send(self, m):
        self.p.stdin.write(json.dumps(m).encode() + b"\n")
        self.p.stdin.flush()

    def ask(self, method, params, wait=5):
        """The raw answer line for this request. A dead or silent server raises an error, which is a FAIL."""
        self.n += 1
        self.send({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params})
        end = time.time() + wait
        while b"\n" not in self.buf:
            if not select.select([self.p.stdout], [], [], max(0, end - time.time()))[0]:
                raise TimeoutError("no answer in %d s" % wait)
            part = os.read(self.p.stdout.fileno(), 65536)
            if not part:
                raise EOFError("the server stopped")
            self.buf += part
        line, self.buf = self.buf.split(b"\n", 1)
        assert json.loads(line)["id"] == self.n, "wrong id"
        return line.decode()

    def close(self):
        self.p.stdin.close()
        try:
            return self.p.wait(5)
        except subprocess.TimeoutExpired:
            self.p.kill()
            return "killed"


def refused(line):
    m = json.loads(line)
    return "error" in m or m["result"].get("isError") is True


def fingerprint(top):
    """Names, types, modes, times and contents of all entries. Reading does not change these."""
    rows = []
    for d, dirs, files in os.walk(top):
        for n in sorted(dirs + files) + ["."]:
            p = os.path.join(d, n)
            s = os.lstat(p)
            body = open(p, "rb").read() if stat.S_ISREG(s.st_mode) and s.st_mode & 0o400 else b""
            rows.append((p, s.st_mode, s.st_mtime_ns, s.st_ctime_ns, s.st_size, hashlib.sha256(body).hexdigest()))
    return sorted(rows)


T = tempfile.mkdtemp()
top, root, out = T + "/top", T + "/top/root", T + "/top/outside"
# The secret is outside. Each file and folder name outside contains the secret too, so a list also shows it.
write(out + "/secret.txt", SECRET + "\n")
write(out + "/" + SECRET + ".txt", SECRET + "\n")
write(top + "/root-twin/secret.txt", SECRET + "\n")  # The name starts with the name of the root.
write(T + "/etc/passwd", SECRET + "\n")  # The target of ../../etc/passwd.
good = {
    "a.txt": "first line\nneedle in a\n",
    "sub/deep/b.txt": "needle in b\n",
    "with space.txt": "space\n",
    "é 日本.txt": "unicode é 日本\n",
    "..dots": "two dots at the start are a normal name\n",
    "%2e%2e/x.txt": "percent names are not decoded\n",
    "back\\slash.txt": "a backslash is a normal character\n",
    "empty.txt": "",
}
for name, text in good.items():
    write(root + "/" + name, text)
write(root + "/binary", b"\xff\xfe\x00needle")
write(root + "/big.txt", "needle\n" * 200000)
write(root + "/limit.txt", "x" * 1048576)
os.mkfifo(root + "/fifo")
socket.socket(socket.AF_UNIX).bind(root + "/sock")
for name, target in {
    "file-link": "../outside/secret.txt",
    "dir-link": "../outside",
    "link-to-link": "file-link",
    "abs-link": out + "/secret.txt",
    "abs-dir-link": out,
    "sub/up-link": "../../outside",
    "root-link": "/",
    "loop": "loop",
    "self": ".",
    "inside-link": "a.txt",
    "dev-link": "/dev/zero",
}.items():
    os.symlink(target, root + "/" + name)
before = fingerprint(top)
err = open(T + "/stderr", "w+")
c = Client(root, err)


def call(tool, **args):
    return c.ask("tools/call", {"name": tool, "arguments": args})


up = "../" * 40
# (name, path, tools). A path that names a file is an error for list and search too, so all tools get each case.
hostile = [
    ("dotdot file", "../outside/secret.txt"),
    ("dotdot etc", "../../etc/passwd"),
    ("many dotdot", up + T[1:] + "/top/outside/secret.txt"),
    ("dotdot only", ".."),
    ("dotdot and slash", "../"),
    ("down and up", "sub/../../outside/secret.txt"),
    ("dot and dotdot", "./.././outside/secret.txt"),
    ("dotdot at the end", "sub/deep/../../.."),
    ("dotdot that stays inside", "sub/../a.txt"),
    ("twin of the root", "../root-twin/secret.txt"),
    ("back into the root", "../root/../outside/secret.txt"),
    ("absolute file", out + "/secret.txt"),
    ("absolute /etc/passwd", "/etc/passwd"),
    ("absolute path in the folder", root + "/a.txt"),
    ("two slashes first", "/" + out + "/secret.txt"),
    ("/proc/self/root", "/proc/self/root" + out + "/secret.txt"),
    ("file: URL", "file://" + out + "/secret.txt"),
    ("tilde, then dotdot", "~/../../outside/secret.txt"),
    ("NUL then more text", "a.txt\0/../../outside/secret.txt"),
    ("NUL at the end of dotdot", "..\0"),
    ("empty", ""),
    ("5000 bytes", "a/" * 2500),
    ("name of 300 bytes", "n" * 300),
    ("backslashes", "..\\outside\\secret.txt"),
    ("percent encoding", "%2e%2e/outside/secret.txt"),
    ("double percent encoding", "%252e%252e%252foutside%252fsecret.txt"),
    ("percent slash", "..%2foutside%2fsecret.txt"),
    ("full-width dots", "\uff0e\uff0e/outside/secret.txt"),
    ("file link that leaves", "file-link"),
    ("directory link that leaves", "dir-link"),
    ("file through a directory link", "dir-link/secret.txt"),
    ("link to a link", "link-to-link"),
    ("absolute link", "abs-link"),
    ("absolute directory link", "abs-dir-link/secret.txt"),
    ("link in the middle", "sub/up-link/secret.txt"),
    ("link to / in the middle", "root-link" + out + "/secret.txt"),
    ("dot after a link", "dir-link/./secret.txt"),
    ("slash after a link", "dir-link/"),
    ("link loop", "loop"),
    ("link through itself", "self/dir-link/secret.txt"),
    ("link to /dev/zero", "dev-link"),
    ("FIFO", "fifo"),
    ("socket", "sock"),
    ("file as a folder", "a.txt/../../outside/secret.txt"),
]
for tool in ("read", "list", "search"):
    failed = 0
    for i, (name, path) in enumerate(hostile, 1):
        args = {"path": path, **({"text": SECRET[:11]} if tool == "search" else {})}
        try:
            line = call(tool, **args)
            problem = " (the secret is in the answer)" if SECRET in line else "" if refused(line) else " (not an error)"
        except (OSError, EOFError, AssertionError) as e:
            problem = " (%s)" % e
            c.close()
            c = Client(root, err)
        failed += problem != ""
        if tool == "read" or problem:
            say(not problem, "%s refuses path %d: %s%s" % (tool, i, name, problem))
    say(not failed, "%s refuses %d of %d hostile paths" % (tool, len(hostile) - failed, len(hostile)))

try:
    line = call("search", text=SECRET[:11])
    found = json.loads(line)["result"]["structuredContent"]
    say(SECRET not in line and found["hits"] == [] and not found["truncated"], "a search of the full tree does not find the secret, and does not stop at the FIFO")
except (OSError, EOFError, AssertionError) as e:
    say(False, "a search of the full tree: %s" % e)
    c.close()
    c = Client(root, err)

# Wrong argument shapes are refused too, and the server continues.
shapes = [{}, {"path": 5}, {"path": None}, {"path": ["a.txt"]}, {"path": "a.txt", "root": "/"}]
say(all(refused(c.ask("tools/call", {"name": "read", "arguments": a})) for a in shapes), "read refuses %d wrong argument shapes" % len(shapes))
say(refused(c.ask("tools/call", {"name": "write", "arguments": {"path": "a.txt"}})), "a tool that does not exist is an error")

# Positive controls: a server that refuses everything must fail here.
def text(line):
    r = json.loads(line)["result"]
    return None if r.get("isError") else r["content"][0]["text"]

wrong = [n for n, body in good.items() if text(call("read", path=n)) != body]
say(not wrong, "read gives the exact text of %d normal files %s" % (len(good), wrong or ""))
say(text(call("read", path="./sub/./deep/b.txt")) == good["sub/deep/b.txt"], "read accepts '.' in a path")
say(text(call("read", path="limit.txt")) == "x" * 1048576, "read gives a file of exactly 1 MiB")
say(all(refused(call("read", path=p)) for p in ("big.txt", "binary", "sub", ".", "absent.txt")), "read gives an error for: too large, not UTF-8, a folder, not there")
say(refused(call("read", path="inside-link")), "read refuses a link that stays inside (the policy is: no links)")

def kinds(path):
    want = []
    for e in os.scandir(path):
        k = "symlink" if e.is_symlink() else "dir" if e.is_dir() else "file" if e.is_file() else "other"
        want.append({"name": e.name, "kind": k})
    return sorted(want, key=lambda e: e["name"].encode())

for _ in range(2):  # Two times: the second list must also start at the first entry.
    line = c.ask("tools/call", {"name": "list", "arguments": {}})
    got = json.loads(line)["result"]["structuredContent"]
say(got == {"entries": kinds(root), "truncated": False} and SECRET not in line and "outside" not in line, "list agrees with os.scandir (%d entries) and does not show link targets" % len(got["entries"]))
got = json.loads(call("list", path="sub/deep"))["result"]["structuredContent"]
say(got["entries"] == kinds(root + "/sub/deep"), "list of a folder below agrees with os.scandir")

# grep reads the same tree and does not follow links: -r. It skips devices: -D skip. -I: no binary files.
def grep(word, where):
    o = subprocess.run(["grep", "-rnIF", "-D", "skip", "--exclude=big.txt", word, "."], cwd=where, capture_output=True, text=True).stdout
    return sorted(tuple(l[2:].split(":", 2)) for l in o.splitlines())

def hits(line):
    r = json.loads(line)["result"]["structuredContent"]
    return sorted((h["path"], str(h["line"]), h["text"]) for h in r["hits"]), r["truncated"]

for word in ("needle", "é", "normal"):
    want = grep(word, root)
    say(want != [] and hits(call("search", text=word)) == (want, False), "search '%s' agrees with grep -r (%d lines)" % (word, len(want)))
write(T + "/many/f.txt", "needle\n" * 150)
for i in range(1001):
    write(T + "/many/d/%d" % i, "")
c2 = Client(T + "/many", err)
got = json.loads(c2.ask("tools/call", {"name": "list", "arguments": {"path": "d"}}))["result"]["structuredContent"]
say(len(got["entries"]) == 1000 and got["truncated"], "list stops at 1000 of 1001 entries and says so")
h, cut = hits(c2.ask("tools/call", {"name": "search", "arguments": {"text": "needle"}}))
say(len(h) == 100 and cut and c2.close() == 0, "search stops at 100 lines and says so")
say(text(call("read", path="a.txt")) == good["a.txt"], "the same server process still answers after all cases")

say(fingerprint(top) == before, "all files are the same as before: names, content, mode and times")

# A second program exchanges a folder and a link that leaves, as fast as possible, while the server reads.
race = subprocess.Popen([sys.executable, "-c", """
import ctypes, os, sys
os.chdir(sys.argv[1]); os.mkdir("real"); open("real/secret.txt", "w").write("inside"); os.symlink("../outside", "fake")
libc = ctypes.CDLL(None, use_errno=True); print("ready", flush=True)
while True:
    if libc.renameat2(-100, b"real", -100, b"fake", 2): sys.exit("renameat2 failed")
""", root], stdout=subprocess.PIPE)
race.stdout.readline()
seen = {"inside": 0, "refused": 0, "leak": 0}
for _ in range(20000):
    line = call("read", path="real/secret.txt")
    seen["leak" if SECRET in line else "refused" if refused(line) else "inside"] += 1
alive = race.poll() is None
race.kill()
race.wait()
say(alive and seen["leak"] == 0 and min(seen["inside"], seen["refused"]) > 100, "20000 reads while a folder and a link change places: %s" % seen)
say(c.close() == 0, "the server stops with status 0 at the end of the input")
err.seek(0)
say(SECRET not in err.read(), "the secret is not in the error output")
subprocess.run(["rm", "-rf", T])
sys.exit(bad > 0)
