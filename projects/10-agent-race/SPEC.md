# Task: `ledger`, a small expense program

Write one command-line program. It keeps expenses in one JSON file. Its behavior is tested from the outside with tests that you do not see. All tests come from this text.

## The file

The environment variable `LEDGER_FILE` gives the path. If it is not set, use `ledger.json` in the current folder. The format is one JSON object:

```json
{"next_id": 3, "entries": [{"id": 1, "cents": 1250, "tag": "food"}, {"id": 2, "cents": 300, "tag": "bus"}]}
```

- White space between JSON tokens and the order of the keys in an object have no meaning.
- A file that does not exist is an empty ledger: `{"next_id": 1, "entries": []}`.
- A file is **valid** only if all of this is true: it is one JSON object with exactly the two keys `next_id` and `entries`; each entry has exactly the three keys `id`, `cents` and `tag`; the ids are integers of at least 1, go up strictly in the list, and are less than `next_id`; `next_id` is an integer from 1 to 9007199254740991; `cents` and `tag` obey the rules below; the sum of all `cents` is at most 9223372036854775807. An empty file is not valid.

## Values

- `CENTS`: decimal digits only, no sign, no leading zero, from 1 to 1000000000000000000.
- `TAG`: 1 to 32 characters. Each one is `a` to `z`, `0` to `9` or `-`.
- `ID`: decimal digits only, no sign, no leading zero, from 1 to 9007199254740991.
- `PEOPLE`: decimal digits only, no sign, no leading zero, from 1 to 1000.

## Commands

| Command | Effect | Output on stdout |
|---|---|---|
| `add CENTS TAG` | Adds an entry with the id `next_id`, then adds 1 to `next_id` | `added ID` |
| `remove ID` | Removes the entry. An id is never used again | `removed ID` |
| `list` | | One line for each entry, by id: `ID CENTS TAG` |
| `total` | | The sum of all entries, for example `1550` |
| `total TAG` | | The sum of the entries with this tag; `0` if there are none |
| `report` | | One line for each tag that has entries: `TAG SUM COUNT`. The largest sum is first. For equal sums, the order is by tag, ascending by byte |
| `split CENTS PEOPLE` | Does not use the file | The shares, with one space between them. The sum of the shares is `CENTS`. Two shares differ by at most 1. Larger shares are first |

Each output line ends with one newline. An empty `list` or `report` prints nothing.

## Errors

For each error, stdout is empty, stderr starts with `error: `, and the file does not change by one byte.

| Exit status | Cause |
|--:|---|
| 0 | No error |
| 2 | No command, an unknown command, a wrong number of arguments, an argument that breaks a rule in "Values", an id that does not exist, or an `add` that makes the sum larger than 9223372036854775807 or needs a `next_id` larger than 9007199254740991 |
| 3 | The file exists and is not valid |
| 4 | The operating system refuses to read or write the file, for example because the folder does not exist or the path is a folder |

If more than one cause is true, check the arguments first (2), then read the file (4), then check that it is valid (3), then the rules that need the file (2). `split` does not read the file.

## Safety

- `list`, `total`, `report` and `split` do not create or change a file.
- If the program is killed at any moment, the file is complete: it is the old version or the new version.
- When many `add` and `remove` commands run at the same time, none is lost, and no id is used two times. Each command waits for the others; it does not fail because another one runs.
- A lock or a temporary file that stays after a killed process must not block or break the next command. You can put extra files beside the ledger file.

## Delivery

- `sh build.sh` in this folder makes the executable file `./ledger` for Linux x86-64. It must work without a network connection.
- Use only the standard library of the language. Do not start other programs from `ledger`.
