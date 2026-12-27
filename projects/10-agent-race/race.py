"""Run the race: race.py OUT_FOLDER LANGUAGE:RUN...     for example: race.py /somewhere/race blood:1 rust:1 go:1
Each run is a new Claude Code process without settings, hooks, skills, memory or MCP servers. It works in its own folder.
Its shell can start only ./x, which runs one command in WSL in that folder. The hidden tests stay outside and run after the end."""
import json, os, re, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
MODEL, MINUTES, DOLLARS = "claude-opus-5-6", 45, 15 # the same limits for each run

ENV = {"blood": ". ~/blood-tools/env.sh", "rust": 'export PATH=$HOME/race-tools/rust/bin:$PATH CARGO_NET_OFFLINE=true', "go": 'export PATH=$HOME/race-tools/go/bin:$PATH GOPROXY=off GOTOOLCHAIN=local'}
NAME = {"blood": "Blood 0.0.25", "rust": "Rust 1.101.0", "go": "Go 1.27.5"}
DOCS = {"blood": "Blood is new, so do not trust your memory of it. Its guide for agents is ~/blood-tools/src/skills/blood/SKILL.md, and `blood guide` prints more. Read them with ./x.",
        "rust": "`rustc`, `cargo` and `cargo clippy` are installed.", "go": "`go` with `go vet` is installed."}
PROMPT = """Read SPEC.md in this folder. Write the program in {name}, in this folder, and test it well before you stop. Hidden tests will check it.
The commands run on Linux. Your shell accepts only this form: ./x 'COMMAND' . It runs COMMAND with sh on Linux in this folder, for example ./x 'sh build.sh && ./ledger list'. Use one ./x for each call, with no pipe or && outside the quotes.
{docs}
This folder is on a slow shared disk. The hidden tests run on a normal Linux disk, so test locks and speed in a copy below /tmp.
Stay in this folder, except to read the documentation of the language. There is no network. Nobody can answer questions. You have at most {minutes} minutes."""

def wsl(path): return re.sub(r"^([A-Za-z]):", lambda m: "/mnt/" + m[1].lower(), path.replace("\\", "/"))
def linux(script, **kw): return subprocess.run(["wsl", "-d", "Ubuntu", "--", "bash", wsl(script)], capture_output=True, encoding="utf8", errors="replace", stdin=subprocess.DEVNULL, **kw)
def write(path, text):
    with open(path, "w", encoding="utf8", newline="\n") as f: f.write(text)

def run(out, language, number):
    name = f"{language}-{number}"; work = os.path.join(out, name)
    if os.path.exists(work): sys.exit(f"{work} exists. A run is not repeated or replaced.")
    os.makedirs(work); shutil.copy(os.path.join(HERE, "SPEC.md"), work)
    write(os.path.join(out, name + ".sh"), f"{ENV[language]}\ncd '{wsl(work)}' && exec sh \"$1\"\n")
    write(os.path.join(work, "x"), f"#!/bin/sh\nprintf '%s\\n' \"$1\" > .x-$$\nMSYS_NO_PATHCONV=1 wsl -d Ubuntu -- bash '{wsl(out)}/{name}.sh' .x-$$ </dev/null 2>&1; r=$?; rm .x-$$; exit $r\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")} | {"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "BASH_DEFAULT_TIMEOUT_MS": "300000"}
    prompt = PROMPT.format(name=NAME[language], docs=DOCS[language], minutes=MINUTES)
    start = time.monotonic()
    with open(os.path.join(out, name + ".jsonl"), "w", encoding="utf8") as log:
        p = subprocess.Popen([shutil.which("claude"), "-p", prompt, "--model", MODEL, "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands", "--tools", "Bash,Read,Write,Edit,Glob,Grep",
            "--allowedTools", "Bash(./x:*)", "Read(./**)", "Write(./**)", "Edit(./**)", "Glob", "Grep", "--permission-mode", "dontAsk", "--max-budget-usd", str(DOLLARS), "--output-format", "stream-json", "--verbose"], cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
        try: p.wait(MINUTES * 60); end = "finished"
        except subprocess.TimeoutExpired: p.kill(); p.wait(); end = "time limit"
    return score(out, name, end, round(time.monotonic() - start))

def score(out, name, end, seconds):
    language = name.split("-")[0]; work = os.path.join(out, name)
    events = [json.loads(l) for l in open(os.path.join(out, name + ".jsonl"), encoding="utf8") if l.startswith("{")]
    last = next((e for e in reversed(events) if e.get("type") == "result"), {})
    calls, failed = {}, 0
    for e in events:
        for c in e.get("message", {}).get("content", []) if e.get("type") in ("assistant", "user") else []:
            if isinstance(c, dict) and c.get("type") == "tool_use": calls[c["id"]] = json.dumps(c["input"])
    # Build in a new folder on the Linux disk, then run the hidden tests three times, because some of them depend on time.
    write(os.path.join(out, name + ".test.sh"), f"""{ENV[language]}
T=$(mktemp -d); cp -r '{wsl(work)}' $T/p; cd $T/p; rm -rf ledger target; sh build.sh >$T/log 2>&1 || {{ tail -20 $T/log; }}
[ -x ledger ] && for i in 1 2 3; do python3 '{wsl(HERE)}/hidden_tests.py' ./ledger; done; rm -rf $T\n""")
    r = linux(os.path.join(out, name + ".test.sh")); write(os.path.join(out, name + ".tests.txt"), r.stdout + r.stderr)
    counts = [int(x) for x in re.findall(r"^(\d+) of \d+ tests passed", r.stdout, re.M)]
    u = last.get("usage", {})
    d = {"language": NAME[language], "run": int(name.split("-")[1]), "model": MODEL, "end": end if last.get("subtype") == "success" else f"{end}, {last.get('subtype')}", "seconds": seconds, "turns": last.get("num_turns"),
         "hidden_tests_passed": counts, "hidden_tests": 34, "tests_that_fail": sorted(set(re.findall(r"^FAIL ([^|]*) \|", r.stdout, re.M))),
         "tokens": {k: u.get(k) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")}, "list_price_usd": round(last.get("total_cost_usd", 0), 2),
         "shell_calls": sum("./x" in c for c in calls.values()), "denied_calls": len(last.get("permission_denials", [])),
         "looked_outside": sorted({m for c in calls.values() for m in re.findall(r"hidden_tests|agent-race|blood-work|01-ledger|reference\.py|race/(?:blood|rust|go)-\d", c)} - {f"race/{name}"})}
    write(os.path.join(out, name + ".json"), json.dumps(d, indent=1) + "\n"); print(json.dumps(d, indent=1), flush=True)

if __name__ == "__main__":
    out = os.path.abspath(sys.argv[1]); os.makedirs(out, exist_ok=True)
    for item in sys.argv[2:]: run(out, *item.split(":"))
