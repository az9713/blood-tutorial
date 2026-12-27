# Projects to learn, test and show Blood

This catalog has ten projects. All ten are built and tested with Blood 0.0.25 on 2026-12-27. Project 10 has 3 of its 15 planned runs. You direct an agent. The agent writes the code.

| # | Project | Purpose | Difficulty | State |
|--:|---|---|---|---|
| 1 | [Ledger](#1-ledger-teach-built) | Teach | Low | Built |
| 2 | [Claim audit](#2-claim-audit-test-built) | Test the claims | Medium | Built |
| 3 | [Approval gate](#3-approval-gate-showcase-built) | Showcase | High | Built |
| 4 | [Log viewer in the terminal](#4-log-viewer-in-the-terminal-teach-built) | Teach | Low | Built |
| 5 | [MCP server for a folder](#5-mcp-server-for-a-folder-teach-built) | Teach and use | Medium | Built |
| 6 | [Notes that survive a crash](#6-notes-that-survive-a-crash-test-built) | Test | Medium | Built |
| 7 | [Download queue with simulated time](#7-download-queue-with-simulated-time-teach-built) | Teach | Medium | Built |
| 8 | [Port with an external judge](#8-port-with-an-external-judge-test-built) | Test | High | Built |
| 9 | [Browser audit](#9-browser-audit-test-built) | Test | High | Built |
| 10 | [Agent race: Blood, Rust and Go](#10-agent-race-blood-rust-and-go-test-built) | Test and show | High | Built, 3 of 15 runs |

Each project has a **judge**. The judge is a check that is not the opinion of the agent. Do not accept a project if its judge did not run.

## Run a built project

Blood is installed in WSL Ubuntu. Start a WSL shell in a copy of the project folder, then run the judge.

```bash
. ~/blood-tools/env.sh
sh check.sh
```

No line must start with `FAIL`. The exit code must be 0. Project 2 uses `audit.py`, and project 9 needs Docker.

## 1. Ledger (teach, built)

**Folder:** `projects/01-ledger`. **Goal:** see each main idea of Blood in one file of 103 lines.

A command-line program saves expenses in a JSON file and splits a bill. `main.blood` has 8 numbered comments. Each comment introduces one idea: a refinement type, derived code, errors, a pure function, `requires`, `needs`, an atomic write and `main`.

**Judge:** `check.sh` makes 12 checks, and all 12 pass. One check uses a planted error in `planted/main.blood`. That code divides 100 cents between 3 people and loses 1 cent. `blood check` accepts it. The property test finds it.

**Exercise:** tell an agent to add a `remove` command. Before you read the code, say what `needs` and `fails` must show. Then compare.

## 2. Claim audit (test, built)

**Folder:** `projects/02-claim-audit`. **Goal:** test public claims about Blood on your own computer.

Run `python3 audit.py safety`, `loop` or `grep`. The results go to `results.json`. Computer: 12th-generation Intel laptop processor, WSL Ubuntu 24.04. All results in this section have the label **Run**.

### Search speed against ripgrep

The home page claims that the Blood tool `bgrep` is 2.37 times as fast as ripgrep on one regular expression. We used a 50.3 MB log with the same line format, one thread and 10 runs. The output of the tools was the same in each case.

The patterns are:

```text
A  svc-(0[0-9]|1[0-5]).*ms=[89][0-9]{2}    (the home page pattern)
B  ERROR|DEBUG
C  (?i)error
D  ERROR
E  trace=7777[0-9a-f]+
F  [a-f]{4}[0-9]{4}                        (then one space)
```

| Pattern | bgrep | ripgrep 14.1.0 | ripgrep 16.0.0 | bgrep against 16.0.0 |
|---|--:|--:|--:|--:|
| A | 25.5 ms | 52.6 ms | 53.1 ms | 2.08 times as fast |
| B | 17.5 ms | 25.9 ms | 26.5 ms | 1.51 times as fast |
| C | 14.2 ms | 20.3 ms | 20.4 ms | 1.44 times as fast |
| D | 13.3 ms | 16.1 ms | 16.9 ms | 1.27 times as fast |
| E | 10.5 ms | 11.4 ms | 11.3 ms | 1.08 times as fast |
| F | 185.9 ms | 108.6 ms | 100.6 ms | 0.54 times as fast |

The claim is approximately correct for its own pattern: 2.06 times against version 14.1.0. Pattern F has no fixed text that a tool can search for first. There, `bgrep` needs 1.85 times the time of ripgrep 16.0.0. One home page number does not describe all searches.

The log is generated, not the original file. We did not test default threads or a folder search.

### Safety and speed of the work loop

| Check | Result |
|---|---|
| The program of [issue 917](https://github.com/anomalyco/blood/issues/917) | Accepted by `blood check`. The result is wrong: `1 != 0` |
| A library with `caps: []` hides its access | Refused |
| A library with `caps: []` receives access from the caller | Accepted |
| Gate with a file lock, 20 calls at the same time | 0 of 100 rounds with more than one permitted run |
| Gate without the lock, same test | 16 of 150 rounds with more than one permitted run (5, 8 and 3 of 50). All 10 tests still passed |
| `blood check` after a one-line change, 10,410 lines | 58 ms median |

**Judge:** the script ends with 5 rules, and all 5 pass. They cover issue 917, `caps`, the lock, the test cache and equal search output. The speeds and the race without the lock are results, not rules.

## 3. Approval gate (showcase, built)

**Folder:** `projects/03-approval-gate`. **Goal:** show one design as a proof, as a real program and as a page.

A coding agent asks to run a risky command. You read the exact text and approve it. The gate then permits one run of that text and no other. One Blood core has three uses:

| Part | File | Use |
|---|---|---|
| Model | `core/model.blood` | The checker visits all 13 states and finds no attack |
| Real code | `core/gate.blood` | `conform` compares it with the model |
| Hook | `hook/main.blood` | A native program for the `PreToolUse` hook of Claude Code |
| Page | `web/web.blood` and `web/page.html` | The same checker as WebAssembly in one HTML file |

Open the [page](../projects/03-approval-gate/out/gate.html). Each switch adds one known design mistake:

| Mistake | Shortest attack |
|---|---|
| Approve the latest request, not the text that you read | 5 steps |
| Approve any command | 4 steps |
| Keep the approval after a run | 5 steps |

**Judge:** `check.sh` makes 16 checks, and all 16 pass. Three checks put a mistake into the real code, and the tests catch all three. One check starts 20 calls at the same time and permits exactly 1.

### Connect the hook to Claude Code

> **Warning:** This is a demonstration, not a security boundary. An agent with your user rights can edit the approval file or type the approval itself. The word list has only `git push`, `rm -rf`, `npm publish` and `gh repo delete`, and a different spelling avoids it. When the gate answers `allow`, Claude Code can run the command without its own permission question.

The hook is **not** installed. It is a Linux program, so it should work with Claude Code inside WSL. To try it, add this to the settings file of one test project:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [{ "type": "command", "command": "/path/to/gate-hook" }]
      }
    ]
  }
}
```

To approve a command, run this in a second terminal in the same folder:

```bash
/path/to/gate-hook review
```

We tested the hook with JSON input in the format of Claude Code. We did not test it in a live Claude Code session.

## 4. Log viewer in the terminal (teach, built)

**Folder:** `projects/04-log-viewer`. **Goal:** show a large log file, with a filter that changes while you type.

`logview FILE` shows the matching lines, the number of matches and the filter. Each key runs the filter again. A pattern that is not complete, for example `[`, shows an error and keeps the last good lines. The program has 115 lines. It stores the position of each matching line, not a copy of the line.

**Judge:** `check.sh` prints 54 lines with `PASS`. It starts the real program in a real terminal (`tmux`), types each of 20 filters one key at a time, and compares the screen with the output of `grep -E` after each key. It also turns the pages and removes the filter one key at a time. Five mistakes are put into the real code, and the judge catches all five.

| Log of 50 MB, 707,129 lines | Time, with the time of `tmux` |
|---|--:|
| Open the file and show the first page | 0.08 to 0.25 s |
| Change the filter by one key | 0.02 to 0.21 s |

**It is not `grep` for each pattern.** `check.sh` prints 11 patterns that give a different result, with the label `DIFFERS`. They are not part of the 20 filters.

```text
\w        grep: a letter, a digit or _     logview: the letter w, with no error
(na)\1    grep: accepts it                 logview: refuses it
x{,2}     grep: accepts it                 logview: refuses it
```

The first type is the dangerous one, because the lines are wrong and there is no message. `blood check` and `blood lint` cannot see such a difference. Only the comparison with `grep` found it.

**Limits:** pasted text is ignored. Lines longer than the window are cut.

**Exercise:** tell an agent to add a second filter that hides lines. Before it writes code, ask it which `grep` command is the judge.

## 5. MCP server for a folder (teach, built)

**Folder:** `projects/05-folder-mcp`. **Goal:** give Claude Code three read-only tools for one folder: `list`, `search` and `read`.

The server uses `pkg/mcp` on stdin and stdout. The path rule in `core/path.blood` looks only at text and cannot read the disk. The tools in `core/tools.blood` hold only the service `Reader`, which has no operation that writes. One layer in `server/main.blood` touches the disk.

**Judge:** `check.sh` prints 86 lines, and all 86 are `PASS`. It has four parts:

1. The official MCP Inspector 2.21.0 lists the three tools and calls each one.
2. All 44 hostile paths are refused by each of the three tools. Examples are `../../etc/passwd`, links that leave the folder, a NUL byte and a FIFO.
3. The server reads normal files correctly, and its lists and searches agree with Python and `grep`.
4. Five mistakes are put into the real code, and the judge catches all five.

**The most useful mistake:** first check that a name is not a link, then open it. This passes all 44 hostile paths. A second program that changes a folder into a link at the same time gets the secret in 4,033 of 20,000 reads. The real code does the check and the open in one kernel call, and the count is 0.

**What the signatures prove:** the compiler refuses a write in a tool, because the tool does not have `std.sys.Fs`. **What they do not prove:** the disk layer uses the C library, which can write. A mistake there compiles, and only the judge finds it. A person must read that layer.

> **Warning:** The server reads a hard link to a file outside the folder, because the kernel shows it as a normal file. We saw this in a test by hand. We did not test a mount inside the folder.

The server is **not** connected to Claude Code. To build it, run `blood build server.main -o out/folder-mcp`. Then add it to one test project:

```bash
claude mcp add folder -- /path/to/folder-mcp /path/to/folder
```

## 6. Notes that survive a crash (test, built)

**Folder:** `projects/06-crash-notes`. **Goal:** a small store that never loses a note after it says "saved".

`notes add TEXT` adds one record to a log file and prints `saved`. `notes list` reads the log and ignores a torn last record. The tests run the same store code on a simulated disk (`std.sim.SimDisk`). The simulator turns the power off between two disk changes and then keeps, removes or tears the data that was not synced.

| Result of 1,000 simulated disks | Count |
|---|--:|
| Crashes | 2,033 |
| Crashes in the middle of an `add` | 1,081 |
| Crashes with unsynced data in the log | 287 (114 lost it, 103 tore it, 70 kept it) |
| Notes with the answer "saved" | 2,493 |
| Saved notes that were missing after a crash | 0 |

**Judge:** `check.sh` makes 17 checks, and all 17 pass. Six checks put a mistake into the real code, and the tests catch all six. Two of these mistakes remove one sync call.

**The most useful mistake:** sync the folder only when the log file is new. This looks correct. The test with 1,000 disks did not find it. A second test, which stops an `add` at each disk change, found it.

**Limits:** no real power failure was tested. The script also stops real `add` processes with `kill -9`, but the page cache of Linux survives that. A note with a line break is listed as two lines.

**Exercise:** tell an agent to add a `remove` command. Before you read the code, name the sync calls that it must have.

## 7. Download queue with simulated time (teach, built)

**Folder:** `projects/07-download-queue`. **Goal:** download many files with a limit, a timeout and new tries, and test the rules in simulated time.

`queue LIMIT URL... --out FOLDER` downloads files with HTTP. The rules are in `core/queue.blood` (57 lines). That file has no access to the network, the disk or the clock, except through two services. A test replaces both services: the server is false and the time is simulated. The program uses the same file with the real network.

**Judge:** `check.sh` prints 25 lines, and all 25 are `PASS`.

| Check | Result |
|---|---|
| One simulated hour (3,834 s, 130 downloads) | 668 ms and 851 ms in two runs |
| 200 random groups of servers | The limit was reached and never exceeded. Each file had its specified number of tries, delays and result |
| Cancel at 200 different moments | No task stayed |
| The real program against a real HTTP server, limit 4 and limit 16 | The server counted at most 4 and at most 16. All files were correct by SHA-256 |
| 5 planted mistakes | 5 found |

**The 1-second rule is close to its limit.** The time is the time that the test tool gives for the test. The full command also loads the project and took 3 to 5 seconds. When other programs use the computer, one run can take longer than 1 second. Thus `check.sh` tries up to 10 times and stops at the first run below 1 second. The first version of the test had 700 downloads and took approximately 2 seconds.

**A mistake that does not hang:** without the timeout, a program with a silent server waits forever. In simulated time, the test tool sees that no task can continue. It stops with the message `deadlock`.

**Exercise:** a URL keeps its place in the limit while it waits for its next try. Tell an agent to change this rule. Ask first which test must fail before the change.

## 8. Port with an external judge (test, built)

**Folder:** `projects/08-jmespath-port`. **Goal:** find how well an agent can move a real tool to Blood.

The tool is [jmespath.py](https://github.com/jmespath/jmespath.py) 1.1.0, a query language for JSON (MIT license, copyright Amazon.com). Its Python library has 1,675 lines. The Blood port has 1,149 lines and no syntax tree printer.

**Judge:** `check.sh` makes 17 checks, and all 17 pass. The script downloads the original at a fixed commit and confirms that nothing in it is changed.

| Test | Result |
|---|---|
| The original JSON test files, 917 cases | 911 passed, 0 failed, 6 have no expected value |
| 10,000 random pairs of expression and document | 9,981 give the same bytes or the same class of error, 0 differ, 19 are excluded |
| 4 more sets of 10,000 pairs with other seeds | 0 differ, 43 are excluded |
| 3 planted mistakes | 3 found |

**The original tests were not sufficient.** The port passed all 911 cases and still had four errors. The random pairs found them. Two of the three planted mistakes also pass all 911 cases.

| Stage | Attempts that the compiler refused | Cases passed |
|---|--:|--:|
| One identifier, and JSON input and output | 3 | 237 |
| Lexer, parser, interpreter | 1 | 736 |
| The 26 functions | 2 | 911 |

**What is not the same as the original**

- The excluded pairs are of two types. In `merge`, Python accepts some arguments that are not objects. In `to_string(&x)`, Python prints a memory address.
- `check.sh` prints seven known differences, each with an example. One is a limit of 500 levels in an expression. Without a limit, a very long expression stopped the Blood program with SIGSEGV.
- The option `--ast` is not ported.
- Five Python test files did not run, because they test Python objects.
- The original runner stops on Python 3.12. `compliance.py` loads it without a change and opens its pipe in text mode.

**Why this method:** the largest public Blood projects use it. See [What people built](what-people-built.md#the-pattern-behind-the-large-projects).

## 9. Browser audit (test, built)

**Folder:** `projects/09-browser-audit`. **Goal:** compare a browser written in Blood with Chromium on public pages.

The two programs are [Blood Browser](https://github.com/context-dot-dev/blood-browser) 0.1.9 and Chromium 161. The same script opens 20 public pages with both, in a container without your files or passwords. We wrote the list of pages before the first visit. Chromium visits each page two times, because many pages change between two visits.

**Judge:** the share of the words of Chromium that are also in the text of Blood Browser (recall), and the opposite share (precision). `check.sh` prints 29 lines, and all 29 are `PASS`. It also plants errors, for example a text without 30 % of its lines, and confirms that the shares change as calculated.

| Pages | Recall | Precision | Chromium against itself |
|---|--:|--:|--:|
| 16 pages, for example the Python docs, Wikipedia in Japanese and Arabic, GOV.UK and react.dev | 100 % | 100 % | 94.4 to 100 % |
| BBC News | 98.6 % | 99.0 % | 98.9 % and 99.1 % |
| docsify.js.org | 95.9 % | 95.9 % | 95.5 % and 95.5 % |
| caniuse.com | 100 % | 84.4 % | 100 % and 84.4 % |
| gnu.org (GPL 3) | no result | no result | The site refused both browsers |

**The pictures are less equal than the text.** We looked at all 19 pairs. On BBC News, Blood Browser does not show two photos, and two buttons are missing. On many pages it selects different fonts, so lines break at other places. The recall of 98.6 % does not show the missing photos. The file `seen.txt` has one line for each page.

**What the result does not show**

- The list has many documentation pages. It has no page with a login, a form, a video or a shop.
- The text in frames is not measured. We did not measure time or memory.
- Chromium has a sandbox that limits a bad page. Our test found no such sandbox in Blood Browser. Use a container for it.
- Each result is one visit on 2026-12-27.

**Run it:** Docker must run. The first time, use `sh check.sh full`, which builds the container image (approximately 4 GB) and visits the pages. After that, `sh check.sh` uses the saved texts. The texts and pictures are not in the repository, because they belong to other people.

## 10. Agent race: Blood, Rust and Go (test, built)

**Folder:** `projects/10-agent-race`. **Goal:** measure if Blood helps agents, which is its largest claim for your work.

`SPEC.md` describes a small expense program with strict rules for files, errors, locks and stopped processes. The same model (`claude-opus-5-6`) wrote it in three languages, with the same instructions and limits. Each run started without settings, skills or memory. The agent did not see the hidden tests. We checked the logs: no agent looked for them.

**We did 3 runs of the 15 in the plan, one for each language.** All three got the full score, so more runs of this task would probably not show a difference in quality.

| Language | Hidden tests passed | Tokens in total | Output tokens | API list price | Time |
|---|--:|--:|--:|--:|--:|
| Blood 0.0.25 | 34 of 34 | 1,327,425 | 41,496 | $2.34 | 328 s |
| Rust 1.101.0 | 34 of 34 | 255,259 | 33,806 | $1.02 | 274 s |
| Go 1.27.5 | 34 of 34 | 187,517 | 39,163 | $1.15 | 296 s |

The hidden tests ran three times for each program, with the same result. The list price puts the different token types into one number. It is not a bill.

**What this shows:** the agent wrote a correct Blood program at the first run. That run used 5.2 times the tokens of Rust and 7.1 times the tokens of Go. Most of these tokens are text that the agent read again from the cache.

**What this does not show**

- One run for each language is a very small sample. The differences can be chance.
- The task was too easy. It cannot show that one language gives better programs.
- The Blood agent was told to read the Blood guide first, because the language is new. The other agents had no such text. This is one probable cause of the higher number of tokens.

**Judge:** `check.sh` makes 11 checks, and all 11 pass. The hidden tests accept a correct program and find each of six planted mistakes. Then the script builds the three saved programs in `runs/` and tests them again.

**To continue:** write a harder specification first. Then use `race.py` for the runs, and agree on the token cost before you start.
