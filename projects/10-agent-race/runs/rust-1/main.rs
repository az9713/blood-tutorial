//! `ledger`: keeps expenses in one JSON file. See SPEC.md.
//!
//! Safety model:
//! - Writers hold an advisory lock (flock) on the folder of the ledger file. The
//!   kernel drops it when the process ends, so it can never be stale.
//! - A new version is written to a temporary file and then renamed over the old one.
//!   Readers therefore always see a complete file and need no lock.

use std::collections::HashMap;
use std::ffi::OsString;
use std::fmt;
use std::fs::{self, File, OpenOptions};
use std::io::{self, ErrorKind, Write};
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::process::ExitCode;

const MAX_CENTS: u64 = 1_000_000_000_000_000_000;
const MAX_ID: u64 = 9_007_199_254_740_991;
const MAX_SUM: u64 = i64::MAX as u64;
const MAX_PEOPLE: u64 = 1000;
const MAX_TAG: usize = 32;

struct Error {
    status: u8,
    message: String,
}

type Result<T> = std::result::Result<T, Error>;

fn usage(message: impl Into<String>) -> Error {
    Error { status: 2, message: message.into() }
}

fn invalid(path: &Path, why: &str) -> Error {
    Error { status: 3, message: format!("{} is not a valid ledger: {why}", path.display()) }
}

fn system(path: &Path, err: &io::Error) -> Error {
    Error { status: 4, message: format!("{}: {err}", path.display()) }
}

// ---------------------------------------------------------------- values

#[derive(Clone, Copy, PartialEq, Eq, Hash, PartialOrd, Ord)]
struct Tag {
    // Unused bytes are 0, so the derived order is the byte order of the text.
    bytes: [u8; MAX_TAG],
    len: u8,
}

impl Tag {
    const EMPTY: Tag = Tag { bytes: [0; MAX_TAG], len: 0 };

    /// Appends one character; false if the rules do not allow it.
    fn push(&mut self, c: u8) -> bool {
        let len = usize::from(self.len);
        let ok = len < MAX_TAG && matches!(c, b'a'..=b'z' | b'0'..=b'9' | b'-');
        if ok {
            self.bytes[len] = c;
            self.len += 1;
        }
        ok
    }

    fn parse(text: &[u8]) -> Option<Tag> {
        let mut tag = Tag::EMPTY;
        (!text.is_empty() && text.iter().all(|&c| tag.push(c))).then_some(tag)
    }
}

impl fmt::Display for Tag {
    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {
        f.write_str(std::str::from_utf8(&self.bytes[..usize::from(self.len)]).unwrap_or_default())
    }
}

/// Digits only, no sign, no leading zero, from 1 to `max`.
fn parse_number(text: &[u8], max: u64) -> Option<u64> {
    if text.is_empty() || text.len() > 19 || text[0] == b'0' {
        return None;
    }
    let mut n = 0u64;
    for &c in text {
        if !c.is_ascii_digit() {
            return None;
        }
        n = n * 10 + u64::from(c - b'0'); // 19 digits always fit
    }
    (n <= max).then_some(n)
}

// ---------------------------------------------------------------- ledger and JSON

struct Entry {
    id: u64,
    cents: u64,
    tag: Tag,
}

struct Ledger {
    next_id: u64,
    entries: Vec<Entry>,
}

impl Ledger {
    /// Never overflows: every ledger in memory obeys the limit `MAX_SUM`.
    fn total(&self) -> u64 {
        self.entries.iter().map(|e| e.cents).sum()
    }

    fn to_json(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(40 + self.entries.len() * 56);
        // Writing to a Vec cannot fail, so the results are ignored.
        let _ = write!(out, "{{\"next_id\": {}, \"entries\": [", self.next_id);
        for (i, e) in self.entries.iter().enumerate() {
            let comma = if i > 0 { ", " } else { "" };
            let _ = write!(out, "{comma}{{\"id\": {}, \"cents\": {}, \"tag\": \"{}\"}}", e.id, e.cents, e.tag);
        }
        out.extend_from_slice(b"]}\n");
        out
    }
}

type Parsed<T> = std::result::Result<T, &'static str>;

/// Reads only the JSON that a valid ledger can contain; all else is an error.
struct Parser<'a> {
    text: &'a [u8],
    pos: usize,
}

impl Parser<'_> {
    fn space(&mut self) {
        while let Some(b' ' | b'\t' | b'\n' | b'\r') = self.text.get(self.pos) {
            self.pos += 1;
        }
    }

    /// Skips white space, then takes `c` if it is next.
    fn take(&mut self, c: u8) -> bool {
        self.space();
        let found = self.text.get(self.pos) == Some(&c);
        self.pos += usize::from(found);
        found
    }

    fn expect(&mut self, c: u8, why: &'static str) -> Parsed<()> {
        if self.take(c) { Ok(()) } else { Err(why) }
    }

    fn number(&mut self, max: u64) -> Parsed<u64> {
        self.space();
        let start = self.pos;
        // Take each character of a JSON number, so that 1.0, 1e3 and -1 are refused here.
        while let Some(b'0'..=b'9' | b'.' | b'e' | b'E' | b'+' | b'-') = self.text.get(self.pos) {
            self.pos += 1;
        }
        parse_number(&self.text[start..self.pos], max).ok_or("a number is missing or not permitted")
    }

    /// Reads a string and gives each character to `push`, which can refuse it.
    /// All strings in a ledger are ASCII.
    fn string(&mut self, mut push: impl FnMut(u8) -> bool) -> Parsed<()> {
        const BAD: &str = "a string is missing or not permitted";
        self.expect(b'"', BAD)?;
        loop {
            let mut c = *self.text.get(self.pos).ok_or(BAD)?;
            self.pos += 1;
            if c == b'"' {
                return Ok(());
            }
            if c == b'\\' {
                // The other escapes stand for characters that no key or tag contains.
                let hex = self.text.get(self.pos + 1..self.pos + 5).ok_or(BAD)?;
                if self.text[self.pos] != b'u' {
                    return Err(BAD);
                }
                let mut code = 0;
                for &h in hex {
                    code = code * 16 + char::from(h).to_digit(16).ok_or(BAD)?;
                }
                c = u8::try_from(code).map_err(|_| BAD)?;
                self.pos += 5;
            }
            if !push(c) {
                return Err(BAD);
            }
        }
    }

    /// Reads a key and its colon; gives the index of the key in `keys`.
    fn key(&mut self, keys: &[&str]) -> Parsed<usize> {
        let mut buf = [0u8; 8];
        let mut len = 0;
        self.string(|c| {
            let ok = len < buf.len();
            if ok {
                buf[len] = c;
                len += 1;
            }
            ok
        })?;
        let index = keys.iter().position(|k| k.as_bytes() == &buf[..len]).ok_or("unknown key")?;
        self.expect(b':', "':' is missing")?;
        Ok(index)
    }

    fn entry(&mut self) -> Parsed<Entry> {
        let (mut id, mut cents, mut tag) = (None, None, None);
        self.expect(b'{', "an entry is not an object")?;
        loop {
            let repeated = match self.key(&["id", "cents", "tag"])? {
                0 => id.replace(self.number(MAX_ID)?).is_some(),
                1 => cents.replace(self.number(MAX_CENTS)?).is_some(),
                _ => {
                    let mut text = Tag::EMPTY;
                    self.string(|c| text.push(c))?;
                    if text.len == 0 {
                        return Err("a tag is empty");
                    }
                    tag.replace(text).is_some()
                }
            };
            if repeated {
                return Err("a key is repeated");
            }
            if !self.take(b',') {
                break;
            }
        }
        self.expect(b'}', "an entry does not end correctly")?;
        match (id, cents, tag) {
            (Some(id), Some(cents), Some(tag)) => Ok(Entry { id, cents, tag }),
            _ => Err("an entry has a missing key"),
        }
    }

    fn entries(&mut self) -> Parsed<Vec<Entry>> {
        let mut entries: Vec<Entry> = Vec::new();
        let mut sum = 0;
        self.expect(b'[', "entries is not a list")?;
        if self.take(b']') {
            return Ok(entries);
        }
        loop {
            let entry = self.entry()?;
            if entries.last().is_some_and(|last| last.id >= entry.id) {
                return Err("the ids do not go up");
            }
            sum += entry.cents; // at most MAX_SUM + MAX_CENTS, which fits
            if sum > MAX_SUM {
                return Err("the sum is too large");
            }
            entries.push(entry);
            if !self.take(b',') {
                break;
            }
        }
        self.expect(b']', "the list does not end correctly")?;
        Ok(entries)
    }

    fn ledger(&mut self) -> Parsed<Ledger> {
        let (mut next_id, mut entries) = (None, None);
        self.expect(b'{', "it is not a JSON object")?;
        loop {
            let repeated = match self.key(&["next_id", "entries"])? {
                0 => next_id.replace(self.number(MAX_ID)?).is_some(),
                _ => entries.replace(self.entries()?).is_some(),
            };
            if repeated {
                return Err("a key is repeated");
            }
            if !self.take(b',') {
                break;
            }
        }
        self.expect(b'}', "the object does not end correctly")?;
        self.space();
        if self.pos != self.text.len() {
            return Err("there is text after the object");
        }
        let (Some(next_id), Some(entries)) = (next_id, entries) else {
            return Err("a key is missing");
        };
        if entries.last().is_some_and(|last| last.id >= next_id) {
            return Err("next_id is too small");
        }
        Ok(Ledger { next_id, entries })
    }
}

// ---------------------------------------------------------------- file access

/// The ledger file, with symbolic links followed, so that a rename replaces the
/// real file and all names of one file use the same lock.
struct Store {
    path: PathBuf,
    folder: PathBuf,
}

impl Store {
    fn new() -> Store {
        let mut path = PathBuf::from(std::env::var_os("LEDGER_FILE").unwrap_or_else(|| "ledger.json".into()));
        for _ in 0..40 {
            match fs::read_link(&path) {
                Ok(target) => path = folder_of(&path).join(target),
                Err(_) => break, // not a link; a real problem shows up when we read
            }
        }
        let folder = folder_of(&path);
        Store { path, folder }
    }

    fn read(&self) -> Result<Ledger> {
        let text = match fs::read(&self.path) {
            Ok(text) => text,
            Err(err) if err.kind() == ErrorKind::NotFound => {
                // Only the file itself may be absent, not its folder.
                let name = self.path.as_os_str().as_bytes();
                if name.is_empty() || name.ends_with(b"/") || name.ends_with(b"/.") {
                    return Err(system(&self.path, &err));
                }
                fs::metadata(&self.folder).map_err(|err| system(&self.folder, &err))?;
                return Ok(Ledger { next_id: 1, entries: Vec::new() });
            }
            Err(err) => return Err(system(&self.path, &err)),
        };
        Parser { text: &text, pos: 0 }.ledger().map_err(|why| invalid(&self.path, why))
    }

    /// Waits for the other writers. The lock ends when the file is dropped.
    fn lock(&self) -> Result<File> {
        let folder = File::open(&self.folder).map_err(|err| system(&self.folder, &err))?;
        loop {
            match folder.lock() {
                Ok(()) => return Ok(folder),
                Err(err) if err.kind() == ErrorKind::Interrupted => {}
                Err(err) => return Err(system(&self.folder, &err)),
            }
        }
    }

    /// Reads, changes and replaces the file, all under the lock.
    fn update<T>(&self, change: impl FnOnce(&mut Ledger) -> Result<T>) -> Result<T> {
        let lock = self.lock();
        // Causes in the file go before a failure to lock, as the spec orders them.
        let mut ledger = self.read()?;
        let value = change(&mut ledger)?;
        let _lock = lock?;
        self.replace(&ledger.to_json()).map_err(|err| system(&self.path, &err))?;
        Ok(value)
    }

    fn replace(&self, text: &[u8]) -> io::Result<()> {
        // A rename ignores the permissions of the old file, so test them here.
        let old = match OpenOptions::new().write(true).open(&self.path) {
            Ok(file) => Some(file.metadata()?),
            Err(err) if err.kind() == ErrorKind::NotFound => None,
            Err(err) => return Err(err),
        };
        let (temp, mut file) = self.create_temp()?;
        let result = (|| {
            if let Some(old) = old {
                let new = file.metadata()?;
                if (new.uid(), new.gid()) != (old.uid(), old.gid()) {
                    // Only a privileged user can do this; it is not an error if it fails.
                    let _ = std::os::unix::fs::fchown(&file, Some(old.uid()), Some(old.gid()));
                }
                file.set_permissions(old.permissions())?;
            }
            file.write_all(text)?;
            file.sync_data()?;
            fs::rename(&temp, &self.path)
        })();
        if result.is_err() {
            let _ = fs::remove_file(&temp);
        }
        result
    }

    /// The lock covers the whole folder, so a fixed name is safe, and a file that a
    /// killed process left there is removed by the next writer.
    fn create_temp(&self) -> io::Result<(PathBuf, File)> {
        let mut number = 0;
        loop {
            let name = format!(".ledger-{number}.tmp");
            let temp = self.folder.join(&name);
            number += 1;
            if self.path.file_name().is_some_and(|own| own == name.as_str()) {
                continue;
            }
            let _ = fs::remove_file(&temp);
            match OpenOptions::new().write(true).create_new(true).open(&temp) {
                Ok(file) => return Ok((temp, file)),
                // Something that we cannot remove has this name: use another one.
                Err(err) if err.kind() == ErrorKind::AlreadyExists && number < 100 => {}
                Err(err) => return Err(err),
            }
        }
    }
}

fn folder_of(path: &Path) -> PathBuf {
    match path.parent() {
        Some(parent) if !parent.as_os_str().is_empty() => parent.to_path_buf(),
        _ => PathBuf::from("."),
    }
}

// ---------------------------------------------------------------- commands

enum Command {
    Add(u64, Tag),
    Remove(u64),
    List,
    Total(Option<Tag>),
    Report,
    Split(u64, u64),
}

impl Command {
    fn parse(args: &[OsString]) -> Result<Command> {
        let number = |name: &str, text: &[u8], max| {
            parse_number(text, max).ok_or_else(|| usage(format!("{name} must be a whole number from 1 to {max}")))
        };
        let tag = |text: &[u8]| {
            Tag::parse(text).ok_or_else(|| usage("TAG must be 1 to 32 characters from a-z, 0-9 and '-'"))
        };
        let args: Vec<&[u8]> = args.iter().map(|arg| arg.as_bytes()).collect();
        match args[..] {
            [b"add", cents, name] => Ok(Command::Add(number("CENTS", cents, MAX_CENTS)?, tag(name)?)),
            [b"remove", id] => Ok(Command::Remove(number("ID", id, MAX_ID)?)),
            [b"list"] => Ok(Command::List),
            [b"total"] => Ok(Command::Total(None)),
            [b"total", name] => Ok(Command::Total(Some(tag(name)?))),
            [b"report"] => Ok(Command::Report),
            [b"split", cents, people] => {
                Ok(Command::Split(number("CENTS", cents, MAX_CENTS)?, number("PEOPLE", people, MAX_PEOPLE)?))
            }
            [] => Err(usage("no command; use add, remove, list, total, report or split")),
            [b"add" | b"remove" | b"list" | b"total" | b"report" | b"split", ..] => {
                Err(usage("wrong number of arguments"))
            }
            _ => Err(usage("unknown command; use add, remove, list, total, report or split")),
        }
    }

    fn changes_file(&self) -> bool {
        matches!(self, Command::Add(..) | Command::Remove(_))
    }

    /// Runs the command and gives its output.
    fn run(&self) -> Result<Vec<u8>> {
        let store = Store::new();
        let mut out = Vec::new();
        // Writing to a Vec cannot fail, so those results are ignored.
        match *self {
            Command::Add(cents, tag) => {
                let id = store.update(|ledger| {
                    if ledger.total() + cents > MAX_SUM {
                        return Err(usage(format!("the sum would be larger than {MAX_SUM}")));
                    }
                    if ledger.next_id >= MAX_ID {
                        return Err(usage("there are no more ids"));
                    }
                    let id = ledger.next_id;
                    ledger.entries.push(Entry { id, cents, tag });
                    ledger.next_id += 1;
                    Ok(id)
                })?;
                let _ = writeln!(out, "added {id}");
            }
            Command::Remove(id) => {
                store.update(|ledger| {
                    let found = ledger.entries.binary_search_by_key(&id, |e| e.id);
                    let index = found.map_err(|_| usage(format!("there is no entry with the id {id}")))?;
                    ledger.entries.remove(index);
                    Ok(())
                })?;
                let _ = writeln!(out, "removed {id}");
            }
            Command::List => {
                for e in store.read()?.entries {
                    let _ = writeln!(out, "{} {} {}", e.id, e.cents, e.tag);
                }
            }
            Command::Total(tag) => {
                let ledger = store.read()?;
                let wanted = ledger.entries.iter().filter(|e| tag.is_none_or(|tag| tag == e.tag));
                let _ = writeln!(out, "{}", wanted.map(|e| e.cents).sum::<u64>());
            }
            Command::Report => {
                let mut tags: HashMap<Tag, (u64, u64)> = HashMap::new();
                for e in store.read()?.entries {
                    let (sum, count) = tags.entry(e.tag).or_default();
                    *sum += e.cents;
                    *count += 1;
                }
                let mut rows: Vec<_> = tags.into_iter().collect();
                rows.sort_unstable_by(|(tag_a, (a, _)), (tag_b, (b, _))| b.cmp(a).then(tag_a.cmp(tag_b)));
                for (tag, (sum, count)) in rows {
                    let _ = writeln!(out, "{tag} {sum} {count}");
                }
            }
            Command::Split(cents, people) => {
                let (share, larger) = (cents / people, cents % people);
                let shares: Vec<String> =
                    (0..people).map(|i| (share + u64::from(i < larger)).to_string()).collect();
                let _ = writeln!(out, "{}", shares.join(" "));
            }
        }
        Ok(out)
    }
}

fn run() -> Result<()> {
    let args: Vec<OsString> = std::env::args_os().skip(1).collect();
    let command = Command::parse(&args)?;
    let out = command.run()?;
    let mut stdout = io::stdout().lock();
    match stdout.write_all(&out).and_then(|()| stdout.flush()) {
        Err(err) if command.changes_file() => {
            // The change is made, so an error status would be wrong.
            let _ = writeln!(io::stderr(), "warning: the change is saved, but stdout failed: {err}");
            Ok(())
        }
        Err(err) if err.kind() != ErrorKind::BrokenPipe => Err(system(Path::new("stdout"), &err)),
        _ => Ok(()),
    }
}

/// Without this, a write past the file size limit (`ulimit -f`) kills the process;
/// with it, the write gives a normal error.
fn ignore_file_size_signal() {
    const SIGXFSZ: i32 = 25;
    const SIG_IGN: usize = 1;
    unsafe extern "C" {
        fn signal(number: i32, handler: usize) -> usize;
    }
    // SAFETY: this is the C function `signal`, with valid arguments for Linux x86-64.
    unsafe { signal(SIGXFSZ, SIG_IGN) };
}

fn main() -> ExitCode {
    ignore_file_size_signal();
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(err) => {
            let _ = writeln!(io::stderr(), "error: {}", err.message);
            ExitCode::from(err.status)
        }
    }
}
