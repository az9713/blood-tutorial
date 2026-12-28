# Blood tutorial

A guide to the [Blood programming language](https://github.com/anomalyco/blood) for a person who directs coding agents. It teaches you to read Blood code, to judge it, and to give good instructions to an agent that writes it. Ten working projects support the guide.

Tested version: Blood 0.0.25, on 2026-12-27.

**Start here: [az9713.github.io/blood-tutorial](https://az9713.github.io/blood-tutorial/)**

## Web pages

| Page | Use it to |
|---|---|
| [Guide home](https://az9713.github.io/blood-tutorial/docs/index.html) | See the reading order and the evidence labels |
| [Learn Blood](https://az9713.github.io/blood-tutorial/docs/learn-blood.html) | Understand what Blood is, read the code, and review the work of an agent |
| [Projects](https://az9713.github.io/blood-tutorial/docs/projects.html) | Choose a project that teaches, tests or shows Blood |
| [Unknown unknowns](https://az9713.github.io/blood-tutorial/docs/unknown-unknowns.html) | See the facts that you do not know that you need |
| [What people built](https://az9713.github.io/blood-tutorial/docs/what-people-built.html) | See public Blood projects, with the evidence for each |
| [Approval gate demonstration](https://az9713.github.io/blood-tutorial/projects/03-approval-gate/out/gate.html) | Select a design mistake and play the attack that the checker finds |

## Projects

All ten projects in the catalog are built.

| Folder | Content | Judge |
|---|---|---|
| [`projects/01-ledger`](projects/01-ledger) | A small expense program that shows each main idea of Blood in one file | `sh check.sh` (12 checks) |
| [`projects/02-claim-audit`](projects/02-claim-audit) | Tests of public claims about Blood, with the [results](projects/02-claim-audit/results.json) | `python3 audit.py` (5 rules) |
| [`projects/03-approval-gate`](projects/03-approval-gate) | One design as a proof, a native Claude Code hook and a web page | `sh check.sh` (16 checks) |
| [`projects/04-log-viewer`](projects/04-log-viewer) | A terminal program that filters a 50 MB log while you type | `sh check.sh` (54 checks) |
| [`projects/05-folder-mcp`](projects/05-folder-mcp) | An MCP server with three read-only tools for one folder | `sh check.sh` (86 checks) |
| [`projects/06-crash-notes`](projects/06-crash-notes) | A note store that is tested with 2,033 simulated crashes | `sh check.sh` (17 checks) |
| [`projects/07-download-queue`](projects/07-download-queue) | A download queue that is tested in simulated time and with a real server | `sh check.sh` (25 checks) |
| [`projects/08-jmespath-port`](projects/08-jmespath-port) | A port of the Python tool jmespath.py, compared with the original | `sh check.sh` (17 checks) |
| [`projects/09-browser-audit`](projects/09-browser-audit) | Blood Browser compared with Chromium on 20 public pages | `sh check.sh full` (29 checks, needs Docker) |
| [`projects/10-agent-race`](projects/10-agent-race) | One task for the same model in Blood, Rust and Go: 3 runs, with programs and results | `sh check.sh` (11 checks) |

**A larger project, in its own repo:** [Blood Sport](https://github.com/az9713/blood-sport), a football game for the browser. Blood runs the match, forecasts the result, and tests the tactics of an AI coach. [Play it](https://az9713.github.io/blood-sport/play/) or read the [study report](https://az9713.github.io/blood-sport/report.html).

The approval gate is a demonstration, not a security boundary. Read the [warning](https://az9713.github.io/blood-tutorial/docs/projects.html#connect-the-hook-to-claude-code) before you connect the hook.

## Run a project

1. Install Blood. Follow the [instructions in the Blood repo](https://github.com/anomalyco/blood#readme). We used WSL Ubuntu 24.04.
2. Open a project folder, for example `cd projects/01-ledger`.
3. Run `sh check.sh`. No line must start with `FAIL`, and the exit code must be 0.

Most projects need Python 3. Project 3 also needs `wasm-ld` and Node.js. Project 4 needs `tmux`. Project 5 needs `npx`. Project 8 needs `git` and a network connection. Project 9 needs Docker. Project 10 needs Rust and Go. The `grep` part of project 2 also needs `bgrep` and two versions of ripgrep in `~/blood-tools`. See `grep()` in [`audit.py`](projects/02-claim-audit/audit.py).

## Blood references

- Source code: [github.com/anomalyco/blood](https://github.com/anomalyco/blood)
- Home page: [blood-lang.org](https://blood-lang.org/)
- Official guide for the tested version: [docs/guide at v0.0.25](https://github.com/anomalyco/blood/tree/v0.0.25/docs/guide)

This tutorial is an independent project. The Blood team did not write it.
