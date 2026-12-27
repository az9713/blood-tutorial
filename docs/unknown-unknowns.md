# Your unknown unknowns about Blood

These are facts that change your decisions and that the home page does not put first. Blood 0.0.25, 2026-12-27. The [index](index.md) explains the evidence labels.

## The five with the largest effect on you

| # | You can believe this | The fact | What to do |
|--:|---|---|---|
| 1 | "Proved" means that the program is correct | It means that the model is correct. The code can be different | Demand `conform` and a test with calls at the same time |
| 2 | If `blood check` passes, the code is safe | The compiler accepts some wrong programs | Demand a property test and a planted error |
| 3 | The agent knows Blood | The language is newer than the training data of most models | Give the agent the guide of the installed version |
| 4 | `needs` and `caps` are a sandbox | They show and limit the wiring of services. C code is outside them | Use a container for code that you do not trust |
| 5 | A big project in Blood shows that Blood is ready | It shows that agents write fast. It does not show correctness | Ask for the external judge of the project |

## The full list

### 1. Two languages have the name Blood

`anomalyco/blood` is the language of these pages. `jkindrix/blood` is a different systems language. A search or an agent can mix them. Name the repository in each prompt.

### 2. A proof has a boundary

We proved the approval gate and connected the model to the code with `conform`. All 10 tests passed. Then we removed the file lock, and all 10 tests passed again. With 20 calls at the same time, 16 of 150 rounds permitted a second run. (Run) The model says that a call is one step. The operating system does not promise that.

**Question for the agent:** "Which assumptions does the model make that the real computer does not guarantee?"

### 3. The words for evidence are precise

The checker has five verdicts. `Proved` covers all states of the model. `Bounded` stopped at a limit, and the documents call it "never a proof". `Sampled` tried some cases. `Violated` found an attack. `Unknown` means that the checker has no answer. An agent can write "verified" for all of them. Ask for the exact word.

### 4. The compiler has known errors that give wrong results

[Issue 917](https://github.com/anomalyco/blood/issues/917) is open. Its program passes `blood check` in version 0.0.25 and gives `1` where `0` is correct. (Run) The authors of [BloodyBlender](https://github.com/pavelkondratyukrepo/bloodyblender) also report a compiler error that gives a wrong answer without a warning. (Post) On 2026-12-27, the label for miscompiled programs had 11 open and 17 closed issues.

### 5. A refusal can be the fault of the compiler

[Issue 8939](https://github.com/anomalyco/blood/issues/8939) reports a correct program that the checker refuses. An agent can then change good code again and again. Set a limit: after 3 failed attempts, the agent must stop, make a small example and search the issues.

### 6. No lifetime marks does not mean no borrow rules

The rules are the same type of rules as in Rust. The compiler finds more of the relations itself. A change inside one function can cause an error in a different function. Read the full error, because it names both places.

### 7. `caps: []` stops a hidden access, not a requested one

A library with `caps: []` cannot start a service in secret. If it asks for the service and your code passes it, the compiler accepts it. (Run) Read the `needs` line of each dependency that you call.

### 8. Number conversions lose data without a warning

Arithmetic stops the program when a number becomes too large. A conversion does not: `300` becomes `44` with `.to_u8()`. (Run) People who know that Blood "checks overflow" do not expect this.

### 9. The speed numbers are true for narrow tests

The home page search result is approximately correct on this computer: 2.06 times against its claim of 2.37 times. On a pattern without fixed text, the Blood tool was slower: 185.9 ms against 100.6 ms for ripgrep 16.0.0. (Run) See the [claim audit](projects.md#2-claim-audit-test-built).

### 10. Fast checks are not fast builds

`blood check` needed 58 ms after a one-line change in 10,410 lines. A release build needed 612 ms. (Run) For about 1 million lines, the project publishes 62 seconds for a clean release build against 42 seconds for Cargo. These numbers are from version 0.0.17. (Vendor claim) The large port of Blender needs 15 to 18 GB of memory for its build, by its own notes. (Post)

### 11. The documents are older than the language

Version 0.0.25 arrived on 2026-12-27. The skill for agents names 0.0.23, and some examples on the site name 0.0.19. There were 7 releases in 6 days. Write the version in `package.blood` with `toolchain: "0.0.25"`.

### 12. You depend on one project for almost all parts

Blood has no central package registry. The main repository contains more than 80 packages, from SQL to user interfaces. One person made 3,147 commits. A new compiler needs an existing Blood compiler to build it ([issue 277](https://github.com/anomalyco/blood/issues/277)). The cost to leave Blood is a full rewrite.

### 13. Default maps are not safe for hostile input

`Map` and `Set` use no random seed. A person who chooses the keys can make them slow. Use `std.SecureMap` for keys from the network. (Documented) `blood check` does not tell you.

### 14. Stars and line counts are not quality

Community lists count more than 1,190 projects. Agents wrote many of them after the first release on 22 December 2026. A line count measures the output of agents. It does not measure if the program works. See [What people built](what-people-built.md).

## The ways to lose time

1. Do not start with a graphical user interface. It adds the least stable packages first.
2. Do not argue about one benchmark. Run your own case.
3. Do not learn all the syntax. Learn signatures, failures and evidence first.
4. Do not update Blood in the middle of a task.

## Prompts that find more

Start with the first three.

```text
1. For this Blood program, list each claim that you make about correctness. For each claim, name the evidence:
   type check, lint, runtime contract, example, property test, Sampled, Bounded, Proved, or conform.
   Mark each claim that has no evidence.
```

```text
2. Put 5 different errors into copies of this code, one for each copy. Run `blood check`, `blood lint` and `blood test`.
   Make a table: error, which step found it. Tell me about each error that no step found.
```

```text
3. List what the model assumes about time, order, files and other processes.
   For each assumption, write a test on the real program that breaks it.
```

```text
4. Read package.blood and each dependency. List each service that the program can reach,
   the line that gives the access, and each `allow_ffi: true`.
```

```text
5. Search the open issues of github.com/anomalyco/blood for the features that this code uses.
   For each match, write a small test that shows if version 0.0.25 has the fault.
```

## What we did not test

- Blood on macOS, on arm64 or natively on Windows.
- The user interface, network, database and cryptography packages.
- If agents write better programs in Blood than in Rust or Go. [Project 10](projects.md#10-agent-race-blood-rust-and-go-test-built) measures this.
- The public projects of other people. We read their pages but did not run them.
