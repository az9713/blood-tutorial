# Learn Blood

Tested with Blood 0.0.25 on 2026-12-27, in Ubuntu 24.04 on WSL. The [index](index.md) explains the labels **Run**, **Documented**, **Vendor claim** and **Post**.

## What is Blood?

Blood is a general-purpose programming language. Its compiler makes native programs and WebAssembly modules. The compiler is written in Blood and uses LLVM and Clang to make the machine code. Anomaly, the company that makes OpenCode, publishes it under the MIT licence at [github.com/anomalyco/blood](https://github.com/anomalyco/blood).

Three ideas make it different from most languages:

| Idea | What it means | Why it helps you |
|---|---|---|
| Ownership without a garbage collector | The compiler knows which part of the code owns each value | Many memory errors become compiler errors |
| Typed effects | A function lists the services that it needs and the errors that it raises | You can see from one line if a function can touch a file or the network |
| Tests with replaced services | A test can replace the disk, the clock or the network | An agent can test a disk failure without a real disk failure |

Blood is an early pre-alpha. The project says that it will break compatibility before version 1.0. Its cryptography and TLS code have no audit. The project also says that the ownership checker "still accepts some unsafe programs".

## Is Blood correct for your work?

| Use Blood for | Do not use Blood for |
|---|---|
| Experiments, small tools, command-line programs | Programs that keep the only copy of important data |
| Programs where a disk or network failure must be tested | Programs that protect secrets |
| Small WebAssembly modules for a page | Work that must build without changes next month |
| Work with a strong external check of the result | Work that you can judge only by reading the code |

Blood runs on macOS 15 or later (Apple silicon) and on Linux (x86-64 and arm64). Windows support is experimental. (Documented) On a Windows computer, use WSL.

## How do you read a Blood program?

Read the last function first. `main` lists each service that the program can use. This is `main` from [the ledger project](projects.md#1-ledger-teach-built):

```rust
pub fn main() -> u8 needs { std.sys.Fs, std.sys.Stdio, std.sys.Env } {
```

This program can use files, text input and output, and environment variables. The line has no `std.sys.Net`, so its Blood code has no network service. C code that a package links is outside this rule.

### The signature

A signature is the first line of a function. It answers four questions.

```rust
pub fn add(path: str, cents: u64, category: str) -> u64
    needs { std.sys.Fs } fails { std.sys.IoError, LedgerError } {
```

| Part | Question | Answer here |
|---|---|---|
| `(path: str, cents: u64, category: str)` | What goes in? | Two texts and a whole number |
| `-> u64` | What comes out? | A whole number |
| `needs { std.sys.Fs }` | What can it touch? | Files |
| `fails { std.sys.IoError, LedgerError }` | How can it fail? | A disk error or a ledger error |

A function with no `needs` gets no outside service. A function with no `fails` raises no error that the caller must handle. It can still stop the program with a trap.

### The marks

| Text | Meaning |
|---|---|
| `let x = 0` | Make a variable. You can change it later |
| `load(path)?` | If `load` fails, stop here and pass the error to the caller |
| `parse(text) ?? 0` | If there is no value, use `0`. For an error, this hides the error |
| `try { .. } catch { .. }` | Handle the errors here |
| `fail .BadAmount { .. }` | Raise an error |
| `mut x` in a call | The function can change `x` |
| `move x` in a call | The function takes `x`. You cannot use `x` after this |
| `x.clone()` | Make a full copy |
| `provide { Layer } { .. }` | Choose the real or the test version of a service |
| `@derive(std.Json, Eq)` | The compiler writes the JSON code and the `==` code |
| `Option<T>` with `.Some` and `.None` | A value that can be absent |

Blood has no `import` lines. A name shows its full path, for example `std.sys.Fs`. A comment starts with `//`.

## How does ownership work?

Think of a paper document. One person owns it. Other people can read it at the same time, but nobody can change it while they read. If the owner gives it away, the owner no longer has it.

Blood applies three rules. The examples are real compiler answers. (Run)

**Rule 1. A function reads its input, unless the signature says `mut` or `move`.**

```rust
fn grow(names: Vec<str>) { names.push("bo") }
```

```text
[check] rejected cannot_mutate_immutable_borrow: this argument is a read borrow,
so it cannot be passed `mut`: declare that parameter `mut p: T` in the signature
```

**Rule 2. After `move`, the old name is empty.**

```rust
let n = keep(move names)
(n + names.len()).to_u8()
```

```text
[access] rejected use_after_move: use of moved value `names` (moved at expr 6)
```

**Rule 3. You cannot change a list while something still looks into it.**

```rust
let first = rows[0]
rows.push(Row { n: [2] })
first.n.len().to_u8()
```

```text
[access] rejected live_view: cannot mutate or move `rows` while view `first` borrows it
```

Blood has no lifetime marks such as the `'a` of Rust. The borrow rules are still there. The compiler finds the relation between a view and its owner without your help. A change in the body of a function can therefore make a different function fail. (Documented)

### A value that must be used

A `linear struct` must be used exactly one time. A file lock or a payment is a good example. If the code forgets it, the compiler refuses. (Run)

```text
[access] rejected linear_not_consumed: linear value `t` must be consumed before scope exit
```

## How do failures work?

Blood has two different types of failure.

| Type | Example | What occurs | Exit code |
|---|---|---|---|
| Error | A file does not exist | The caller must handle it or pass it on | 1 if nobody handles it |
| Trap | A number becomes too large, an index is outside a list | The program stops | 101 |

The compiler refuses a call with a forgotten error: `rejected unhandled_failure`. (Run) A trap is not in the signature, so you cannot see it in a review.

```text
blood trap: integer_overflow in overflow:overflow.less at main.blood:3
```

> **Warning:** A number conversion does not trap. It wraps. `-4` with `.to_u64()` gives `18446744073709551612`, and `300` with `.to_u8()` gives `44`. (Run) Look for `.to_u8()`, `.to_u64()` and similar calls on input data.

## What does each check prove?

This section has the largest effect on your work. "It is verified" can mean seven different things.

| Step | What it shows | What it does not show |
|---|---|---|
| `blood check` | Types, ownership and effects are correct | That the logic is correct |
| `blood lint` | Some bad patterns are absent, for example a hidden error | All bad patterns |
| `requires` and `ensures` | A rule was true each time that the program ran | A proof. The program checks the rule while it runs |
| Example test | One input gives one answer | Other inputs |
| Property test | A rule was true for random inputs | A proof. The default is 8 seeds |
| Model with `Proved` | A rule is true in all states of the **model** | That the real code does the same as the model |
| `conform` | The real code followed the model in the tested runs | Two calls at the same time, unless you test that |

We measured three gaps between these steps. (Run)

- `blood check` accepted a function that loses money. It divided 100 cents between 3 people and gave 99. A property test found the error and reduced it to 1 cent and 2 people.
- `blood check` accepted the program of [issue 917](https://github.com/anomalyco/blood/issues/917). The program then gave `1` where `0` is correct. The fault is in the compiler, not in the program.
- We removed the file lock from the [approval gate](projects.md#3-approval-gate-showcase-built). The model was still `Proved` and all 10 tests passed. With 20 calls at the same time, 16 of 150 rounds permitted more than one run. With the lock, 0 of 100 rounds did.

## Which commands do you use?

| Command | Purpose |
|---|---|
| `blood new hello` | Make a project |
| `blood check` | Check types, ownership and effects |
| `blood lint` | Find bad patterns |
| `blood test` | Run the tests. A result that cannot change comes from a cache |
| `blood run` | Run the program |
| `blood build -o hello` | Make a native program |
| `blood guide` | Show the language guide for the installed version |

On a generated project with 2,000 functions and 10,410 lines, we changed one line and measured the time. Median of 7 runs, 12th-generation Intel laptop processor, WSL. (Run)

| Command after a one-line change | Median | Range |
|---|--:|--:|
| `blood check` | 58 ms | 34 to 138 ms |
| `blood build --dev` | 356 ms | 323 to 808 ms |
| `blood test` | 444 ms | 313 to 804 ms |
| `blood build` | 612 ms | 554 to 1,281 ms |

After the change, `blood test` ran 1 of the 40 tests again and used the cache for 39. An agent can thus check its work after each change.

## What does a package permit?

`package.blood` describes a package. The `caps` list says which services the package can start.

```rust
Package {
    name: "ledger"
    entry: "ledger.main"
    caps: [.Fs, .Stdio, .Env]
    toolchain: "0.0.25"
}
```

We tested the limit with a library that has `caps: []`. (Run)

| Test | Result |
|---|---|
| The library starts the environment service in secret | Refused |
| The library asks for the service, and the caller does not list it | Refused |
| The library asks for the service, and the caller lists it | Accepted |

`caps: []` thus stops a library that hides its access. It does not stop a library that asks for access and gets it. A dependency with `allow_ffi: true` can call C code, and the Blood documents say that this "is not a sandbox".

## How do you review Blood code from an agent?

Do these steps in this order. The first four need no knowledge of the syntax.

1. Read `package.blood`. Find each `caps`, each dependency and each `allow_ffi: true`. Ask why each one is there.
2. Read the `needs` list of `main`. Ask about each service that the task does not need.
3. Search for `??` and `_ =>`. Each one can hide an error. `blood lint` finds some of them.
4. Search for `.to_u8()`, `.to_u32()` and `.to_u64()`. Ask what limits the value.
5. Read the tests before the code. Look for a test that replaces the disk or the network and makes it fail.
6. Ask the agent to put one error in the code. At least one test must fail. If all tests pass, the tests are too weak.
7. Run `blood check`, `blood lint` and `blood test` yourself. Read the last line of the test output. `picked=0` means that no test ran.

## What do you tell the agent?

Put this text at the start of a Blood task. It prevents the errors that we saw.

```text
Use Blood from github.com/anomalyco/blood, version 0.0.25. Do not use jkindrix/blood.
Before you write code, run `blood guide` and read share/skill/SKILL.md in the installed toolchain.
Blood is not Rust. It has no `&`, no `use`, no `::` and no lifetimes. Omit `;`.
After each change, run `blood check` and `blood test`. At the end, run `blood lint` also.
Do not use `??` or `_ =>` to hide an error. Tell me about each one that you add.
Set `caps` in package.blood to the smallest list that works.
Add one property test and one test with a simulated disk or network failure.
Then put one error in the code, show me which test fails, and remove the error.
Report the last line of `blood test` exactly.
```

The rule about Rust matters. We wrote 8 very small Blood programs from memory for this guide. The compiler refused 5 of them for a mistake that we did not intend: a wrong list type, `&`, a missing `needs`, a method that does not exist, and two statements on one line. (Run) The error messages were sufficient to repair all 5.

## Key terms

| Term | Definition |
|---|---|
| **Borrow** | Permission to read or change a value that another part of the code owns |
| **Capability (`caps`)** | A service that a package can start |
| **Effect** | A service that a function needs, or an error that it can raise |
| **Layer** | One version of a service, for example the real disk or a disk in memory |
| **Linear value** | A value that the code must use exactly one time |
| **Model** | A small description of a design. The checker tries all its states |
| **Property test** | A test with random inputs and one rule that must stay true |
| **Refinement type** | A type with a rule, for example a number from 1 to 100,000,000 |
| **Trap** | An immediate stop of the program because of a broken rule |
| **View** | A window into a value that a different variable owns |

## You understand Blood when you can do this

1. Look at a signature and say what the function can touch.
2. Explain why `Proved` does not mean that the program is correct.
3. Say which test would find a lost cent, a full disk and two calls at the same time.
4. Find each place in a program where an error disappears.
5. Say what `caps: []` stops and what it does not stop.

Next: build or read one of the [projects](projects.md), then read [Unknown unknowns](unknown-unknowns.md).

## Sources

[blood-lang.org](https://blood-lang.org), the [Blood guide at v0.0.25](https://github.com/anomalyco/blood/tree/v0.0.25/docs/guide), [SECURITY.md](https://github.com/anomalyco/blood/blob/v0.0.25/.github/SECURITY.md), and the programs in `projects/`.
