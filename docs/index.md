# Blood: a guide for a person who directs agents

Blood is a programming language from Anomaly. These pages teach you to read Blood code, to judge it, and to give good instructions to an agent that writes it. Date: 2026-12-27. Tested version: Blood 0.0.25.

| Page | Use it to |
|---|---|
| [Learn Blood](learn-blood.md) | Understand what Blood is, read the code, and review the work of an agent |
| [Projects](projects.md) | Choose a project that teaches, tests or shows Blood. Eight of the ten are built |
| [Unknown unknowns](unknown-unknowns.md) | See the facts that you do not know that you need, and the prompts that find more |
| [What people built](what-people-built.md) | See the browsers, the Blender ports and other public projects, with the evidence for each |

## Read this first

1. Read the first three sections of [Learn Blood](learn-blood.md).
2. Open the [approval gate page](../projects/03-approval-gate/out/gate.html) in a browser. Select one mistake, then select **Play the attack**.
3. Read [Unknown unknowns](unknown-unknowns.md) before you start real work in Blood.

## Evidence labels

Each important claim has one of these labels.

| Label | Meaning |
|---|---|
| **Run** | We ran it on this computer with Blood 0.0.25 |
| **Documented** | The Blood documents say it. We did not test it |
| **Vendor claim** | The maker of the software published the number. We did not reproduce it |
| **Post** | A person wrote it on X or in a README. We did not test it |

## Keep these pages true

- The Markdown files are the source. The HTML files are generated. Do not edit the HTML files.
- Change a page in the same change as the project that it describes.
- After each change, run this command and fix each `BROKEN` line:

```bash
python ~/.claude/skills/technical-docs-writer/scripts/md_to_html.py docs
```

- Blood had 7 releases in 6 days. When you change the Blood version, run the eight judges again and change the version and the date on each page.
