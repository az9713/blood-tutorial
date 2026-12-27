"""The real run: judge.py PROGRAM LIMIT COPIES. A server on localhost counts the open downloads itself."""
import functools, hashlib, http.server, os, random, socket, subprocess, sys, tempfile, threading, time

program, limit, copies = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
TIMEOUT, TRIES, DELAY = 0.6, 3, 0.2
lock, live, starts, answers, peak = threading.Lock(), set(), {}, {}, 0


@functools.cache
def body(path):
    r = random.Random(path)
    return r.randbytes(r.choice([0, 1, 1000, 70_000, 3_000_000]))


def closed(s):
    try:
        return s.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b""
    except BlockingIOError:
        return False
    except OSError:
        return True


class Server(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        global peak
        with lock:
            # A client that stopped a hanging download has closed its connection. It is not open now.
            live.difference_update([s for s in live if closed(s)])
            live.add(self.connection)
            peak = max(peak, len(live))
            starts.setdefault(self.path, []).append(time.monotonic())
            n = len(starts[self.path])
        kind, data = self.path.split("/")[1], body(self.path)
        if kind == "bad" or kind == "flaky" and n == 1:
            time.sleep(0.05)
            self.done()
            answers[self.path, n] = time.monotonic()
            return self.send_error(503)
        if kind == "hang":
            return self.wait()
        self.send_response(200)
        self.send_header("Content-Length", str(len(data) + (kind == "half" or kind == "flaky" and n == 2)))
        self.end_headers()
        if kind == "half":
            self.wfile.write(data)
            return self.wait()
        time.sleep(0.3 if kind == "slow" else 0.05)
        self.wfile.write(data[:-1])
        self.done()  # before the last byte, because the client can continue immediately after it
        self.wfile.write(data[-1:])

    def done(self):
        with lock:
            live.discard(self.connection)

    def wait(self):
        while not closed(self.connection):
            time.sleep(0.02)
        self.done()

    def log_message(self, *a):
        pass


class Http(http.server.ThreadingHTTPServer):
    request_queue_size = 256


bad = 0


def say(ok, text):
    global bad
    bad |= not ok
    print("PASS" if ok else "FAIL", f"limit {limit}: {text}", flush=True)


server = Http(("127.0.0.1", 0), Server)
threading.Thread(target=server.serve_forever, daemon=True).start()
# The try that is good; 0 is never. The long downloads are first, so more than LIMIT of them can be open together.
kinds = {"hang": 0, "half": 0, "slow": 1, "ok": 1, "flaky": 3, "bad": 0}
paths = [f"/{k}/{i}.bin" for k in kinds for i in range(copies)]
for p in paths:
    body(p)  # now, because this work during the run makes the server late
urls = [f"http://127.0.0.1:{server.server_port}{p}" for p in paths]
with tempfile.TemporaryDirectory() as t:
    with open(f"{t}/urls", "w") as f:
        f.write("\n".join(urls[1:]))
    began = time.monotonic()
    cmd = [program, str(limit), urls[0], f"{t}/urls", "--out", f"{t}/out", "--timeout-ms", f"{TIMEOUT * 1000:.0f}", "--tries", f"{TRIES}", "--delay-ms", f"{DELAY * 1000:.0f}"]
    try:
        run = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        say(False, "the program did not end in 60 s")
        sys.exit(1)
    took = time.monotonic() - began
    say(peak == limit, f"the server saw at most {peak} open downloads")
    good = {f"{i + 1}-{p.split('/')[2]}": hashlib.sha256(body(p)).hexdigest() for i, p in enumerate(paths) if kinds[p.split("/")[1]]}
    got = {n: hashlib.sha256(open(f"{t}/out/{n}", "rb").read()).hexdigest() for n in os.listdir(f"{t}/out")}
    say(got == good, f"SHA-256 is equal for {len(good)} files and there is no other file")
lines = run.stdout.splitlines()
ends = [line.split()[:2] for line in lines]
want = [["done", str(kinds[p.split("/")[1]])] if kinds[p.split("/")[1]] else ["failed", str(TRIES)] for p in paths]
say(ends == want and run.returncode == 1, f"one result for each of {len(paths)} URLs, exit {run.returncode}, {took:.1f} s {run.stderr[-200:]}")
say([len(starts[p]) for p in paths] == [kinds[p.split("/")[1]] or TRIES for p in paths], "the server saw the specified number of tries")
# Milliseconds from the specified start of a new try to the start that the server saw.
# After an answer, the delay starts at that answer, so a negative number is always an error.
# With no answer, the timeout starts in the client before the server sees the request. If the server is late, the number is negative.
after = {True: [], False: []}
for p, seen in starts.items():
    for n in range(1, len(seen)):
        if "/flaky/" not in p:
            begin = answers.get((p, n), seen[n - 1] + TIMEOUT)
            after[(p, n) in answers].append(1000 * (seen[n] - begin - DELAY * 2 ** (n - 1)))
for answered, least in ((True, 0), (False, -500 * DELAY)):
    late = after[answered]
    text = "an error answer" if answered else "a timeout"
    say(least <= min(late) and max(late) < 300, f"{len(late)} new tries after {text} start {min(late):.0f} to {max(late):.0f} ms after the specified time")
if bad:
    print("\n".join(lines))
sys.exit(bad)
