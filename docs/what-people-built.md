# What people built in Blood

This page answers the question "Did people build a browser and Blender in Blood?" Yes: there are several browsers and at least three Blender-related projects. None of them replaces Chrome or Blender today. Search date: 2026-12-27, on X, GitHub and the web. We ran only one of these programs: Blood Browser 0.1.9, in [project 9](projects.md#9-browser-audit-test-built). We did not run the others. Numbers come from their authors, unless the text says something different.

## How many projects are there?

- [Awesome Blood by ExtraBinoss](https://github.com/ExtraBinoss/awesome-blood) lists 1,191 entries and 33,546,617 lines of Blood.
- [A post on X from 25 December](https://x.com/mikejt4/status/2136538907219271993) reports 1,545 public repositories from 997 accounts. It gives Blood Watch, a tracker from Anomaly, as its source.

The first public release was on 22 December 2026. Agents wrote much of this code, and some authors say so directly.

## Browsers

| Project | What it is | Stars | State |
|---|---|--:|---|
| [Blood Browser](https://github.com/context-dot-dev/blood-browser) by Context.dev | A browser without a window, for agents and for the collection of page content. One 26 MB file, no Chromium | 2,829 | v0.1.8. No audio or video. No security audit |
| [Hemoglobin](https://github.com/G-man3207/Hemoglobin) | A browser with a window that you share with an agent. Its own HTML, CSS, JavaScript and video code. 30 MB | 80 | v0.4.1. Linux first; macOS and Windows are new. Its author says that some sites do not work |
| [Vixen](https://github.com/adonm/vixen) | A browser with separate processes that have limited permissions | 5 | Early |
| [Bloodbrowser](https://github.com/Tanaboonnnnn/bloodbrowser), [JAY-BROWSER](https://github.com/nightforgeio/JAY-BROWSER) | Browser engines from zero | 0 | Early |
| [Artery](https://github.com/VICTOREB13/Artery) | A Blood window around Chromium. It is not a new engine | 2 | Early |

**Blood Browser has the strongest evidence.** It publishes its results on the public test suites for browsers:

| Test suite | Passed | Share |
|---|--:|--:|
| Web platform tests, script tests | 15,399 of 21,686 | 71.01% |
| Web platform tests, picture comparison | 18,239 of 27,375 | 66.63% |
| test262, the JavaScript language tests | 103,338 of 103,970 | 99.39% |

Its authors report 29 MB of memory for a crawl of 933 pages, against 1,011 MB for Chromium without a window. They also say that the difference is smaller on heavy sites, and that Chrome is better in some cases. They tell you not to open pages that you do not trust on a computer with secrets.

## Blender and 3D

| Project | What it is | Stars | State |
|---|---|--:|---|
| [Blood Blender](https://github.com/lassejlv/blood-blender) | A port of Blender 5.3.1 with a window and an MCP server | 12 | 2,721 of 4,156 features (65.5%) by its own count. Linux and macOS |
| [blender-blood](https://github.com/adityuhkapoor/blender-blood) | A command-line tool that reads and writes 3D files, including `.blend`. It is not a port of Blender | 0 | Early |
| [BloodyBlender](https://github.com/pavelkondratyukrepo/bloodyblender) | An experiment with test reports | 0 | Its author says that it is not usable yet |
| [bloody3d](https://github.com/sylvanismm/bloody3d), [Sculptis](https://github.com/QromaDigital/sculptis), [Scalpta](https://github.com/jhsu/scalpta) | Small 3D tools for agents, without Blender | 3, 2, 0 | Early |
| [Retina](https://github.com/BenGFly/retina) | A program that makes realistic pictures on the graphics card | 79 | Early |
| [Bloodshot](https://github.com/anomalyco/bloodshot) by Anomaly | A film studio that you control with code | 3,887 | Active |

For one more port, we found only [a post on X](https://x.com/Av1dlive/status/2136131020760170743): 12 agents, one session and 27,247 lines.

**Blood Blender is a real port, but it is not complete.** It counts a feature as done only when the result agrees with the real Blender. Armatures and UV operators are at 100%. Python scripts and add-ons are at 0%, and file and asset functions are at 12.3%. In the window, the video editor, the graph editor and the image editor are missing.

A different author [tested it on Windows](https://github.com/pavelkondratyukrepo/bloodyblender/blob/HEAD/docs/reports/09-blood-blender-tested.md) without the window. 17 of 22 modelling cases agreed with Blender 5.2.2 within 0.00001. Two functions passed the tests of the project but gave a different result on ordinary models. The test used Blender 5.2.2 and the port follows 5.3.1, so the version can cause a part of the difference.

> **Note:** [Baku](https://github.com/anomalyco/baku) by Anomaly (1,643 stars) often appears in these discussions. It controls the real Blender for agents. Its repository has 1,633 Rust files and 75 Blood files, so it is not a Blender in Blood.

## Other projects

| Area | Project | What it is | Stars |
|---|---|---|--:|
| Apps | [Leech](https://github.com/cyriltovena/leech) | Shows which files fill a Mac disk | 416 |
| Apps | [Blood Native](https://github.com/erkamyaman/blood-native) | iPhone and Android apps in Blood | 394 |
| Apps | [BloodQL](https://github.com/UrosNikolic/bloodql) | A window for databases | 195 |
| Apps | [Blood Office](https://github.com/saboorsarem/Blood-Office) | Text, spreadsheet and slides | 12 |
| AI | [llama.blood](https://github.com/Heman10x-NGU/llama.blood) | Runs language models locally | 202 |
| AI | [microgpt-blood](https://github.com/vixhal-baraiya/microgpt-blood) | Trains a very small GPT in one file | 127 |
| Tools | [Batatui](https://github.com/orhun/batatui) | A port of the terminal library Ratatui | 98 |
| Tools | [Bloodwright](https://github.com/Thimorrow/bloodwright) | Browser tests, partly compatible with Playwright | 45 |
| Tools | [bloody-tsc](https://github.com/smolcars/bloody-tsc) | An experimental port of the TypeScript 7 compiler | 9 |
| Data | [BloodDB](https://github.com/0xkernveil/BloodDB) | A database with branches, like Git | 112 |
| Systems | [blood-os](https://github.com/rezk2ll/blood-os) | A desktop operating system | 3 |
| Games | [Blood²](https://github.com/wmfeht/blood-squared) | A browser port of the 1997 game Blood | 0 |

## The pattern behind the large projects

The projects with the best evidence have an **external judge** that existed before the project:

| Project | External judge |
|---|---|
| Blood Blender | The result of the real Blender on the same input |
| Blood Browser | The public web platform tests and test262 |
| bloody-tsc | 139,974 compiler tests of TypeScript, all passed by the count of [its README](https://github.com/smolcars/bloody-tsc) |

An agent can work for many hours without you when a program, not a person, says if the result is correct. This is the most useful lesson here for a person who directs agents. [Project 8](projects.md#8-port-with-an-external-judge-test-built) uses it.

The judge also has limits. The decimate and voxel remesh functions of Blood Blender passed its own small tests and failed on ordinary models. Test with your own data also.

## Before you run one of these programs

1. Read the README part about limits and security.
2. Use a container or a separate computer without passwords. We found no public security audit for the browsers.
3. Do not use the `curl ... | sh` command before you read the script.
4. Record the version. Most of these projects change every day.
