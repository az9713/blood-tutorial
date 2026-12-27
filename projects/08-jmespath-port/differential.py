"""Compare the Blood program with the original library: differential.py JMESPATH_DIR JP [SEED [COUNT]].
The rule: both programs give the same JSON text, byte for byte (so 1 is not 1.0, and the key order counts),
or both give the same class of error. The text of an error message is not compared."""
import collections, json, random, subprocess, sys

sys.path.insert(0, sys.argv[1])
import jmespath
from jmespath import exceptions, functions, visitor

R = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 20260108)
COUNT = int(sys.argv[4]) if len(sys.argv) > 4 else 10000

# ---- The original program. Two of its results are not reproducible or not sensible. Each one sets a flag.
flags = set()
visitor._Expression.__repr__ = lambda self: flags.add("to_string prints a memory address") or "?"
merge_spec = functions.Functions.FUNCTION_TABLE["merge"]
original_merge = merge_spec["function"]
def merge(self, *args):
    if not all(isinstance(a, dict) for a in args):
        flags.add("merge accepts a second argument that is not an object")
    return original_merge(self, *args)
merge_spec["function"] = merge

def original(expression, document):
    """The JSON text or the class of the error, and a label for the statistics."""
    flags.clear()
    try:
        value = jmespath.search(expression, document)
        return json.dumps(value, separators=(",", ":")), "null" if value is None else "value"
    except exceptions.ArityError: return "invalid-arity", "invalid-arity"
    except exceptions.JMESPathTypeError: return "invalid-type", "invalid-type"
    except exceptions.UnknownFunctionError: return "unknown-function", "unknown-function"
    except (exceptions.ParseError, exceptions.EmptyExpressionError): return "syntax-error", "syntax-error"
    # The original does not catch these: `1 < 'a'` stops it with a TypeError, a slice step of 0 with a ValueError.
    except TypeError: return "invalid-type", "invalid-type (uncaught TypeError)"
    except (ValueError, OverflowError): return "invalid-value", "invalid-value (uncaught ValueError or OverflowError)"

def blood(pairs):
    lines = "".join(json.dumps(p) + "\n" for p in pairs)
    done = subprocess.run([sys.argv[2], "--batch"], input=lines, capture_output=True, encoding="utf8")
    return [l if l[:1] not in "isu" else l.split(":")[0] for l in done.stdout.split("\n")[:-1]]

# ---- Documents.
KEYS = ["a", "b", "c", "name", "age", "tags", "items", "_x1", "two words", "é", "😀", "q\"uote", "back\\slash", "1st", ""]
INTS = [0, 1, -1, 2, 3, 7, 10, 42, -5, 100, 2**31, 2**53 + 1, -(2**63), 10**25]
FLOATS = [0.0, -0.0, 1.0, 1.5, -2.5, 0.1, 0.2, 0.3, 1e15, 1e16, 1e-4, 1e-5, 1.25e-7, 9007199254740992.0, 1e22, 1e300, 5e-324]
STRINGS = ["", "a", "b", "ab", "abc", "foo", "bar", "zoo", "héllo", "日本", "😀!", "Z", "a\nb", "\u007f", "\u2028", "tab\t", "`", "'", "\"", "\\", "a,b",
           "12", " 12 ", "-7", "+3", "007", "1_000", "1__0", "_1", "1.5", ".5", "5.", "1e3", "1E+400", "inf", "-Infinity", "nan", "0x10", "1 2", "\u00a08\u2003", "-", "e5"]

def number():
    return R.choice([lambda: R.randint(-9, 9), lambda: R.choice(INTS), lambda: R.choice(FLOATS), lambda: round(R.uniform(-100, 100), R.randint(1, 6)), lambda: R.uniform(-1, 1) * 10 ** R.randint(-20, 20)])()

def string():
    return R.choice(STRINGS) if R.random() < 0.8 else "".join(R.choice("abcxyzABC 019éß日😀") for _ in range(R.randint(1, 8)))

def scalar():
    return R.choice([number, number, string, string, lambda: R.random() < 0.5, lambda: None])()

def tree(depth):
    k = R.random()
    if depth == 0 or k < 0.15: return scalar()
    n = R.choice([0, 1, 2, 3, 3, 4, 5])
    if k < 0.45: return {R.choice(KEYS): tree(depth - 1) for _ in range(n)}
    if k < 0.55: return [number() for _ in range(n)]
    if k < 0.62: return [string() for _ in range(n)]
    if k < 0.90:  # objects with the same keys, as in real data
        kinds = {key: R.choice([number, number, string, string, scalar, lambda: tree(depth - 2) if depth > 1 else scalar()]) for key in R.sample(KEYS, R.randint(1, 4))}
        return [{key: make() for key, make in kinds.items() if R.random() < 0.95} for _ in range(n)]
    return [tree(depth - 1) for _ in range(n)]

# ---- Expressions. They follow the document, so that most of them find something.
def look(expression, value):
    try:
        found = jmespath.search(expression, value)
        json.dumps(found)
        return found
    except Exception: return None

def name(key):
    simple = key.isascii() and key.replace("_", "a").isalnum() and not key[0].isdigit()
    return key if simple and R.random() < 0.9 else json.dumps(key, ensure_ascii=R.random() < 0.5)

def literal(value):
    if isinstance(value, str) and R.random() < 0.6 and not value.endswith("\\"):
        return "'" + value.replace("'", "\\'") + "'"
    if R.random() < 0.08: return R.choice(["`foo`", "` bar baz`", "``", "`NaN`", "`1.`", "`01`", "`tru`", "`a\\`b`", "`-0`", "`1e400`", "` [1, 2] `"])
    return "`" + json.dumps(value, ensure_ascii=R.random() < 0.5).replace("`", "\\`") + "`"

def bound(n): return R.choice(["", "", str(R.randint(-n - 2, n + 2))])

def path(value, depth):
    """Steps such as `.a`, `[0]`, `[*]`, `[]`, `[1:3]` and `[?..]` that fit the value."""
    out = ""
    for _ in range(R.choice([1, 1, 2, 2, 3, 4])):
        dot = "." if out else ""
        k = R.random()
        if isinstance(value, dict) and value:
            if k < 0.12: out, value = out + dot + "*", next(iter(value.values()))
            elif k < 0.20: return out + dot + select(value, depth - 1)
            else:
                key = R.choice(list(value)) if k < 0.95 else R.choice(KEYS)
                out, value = out + dot + name(key), value.get(key)
        elif isinstance(value, list):
            n = len(value)
            first = value[0] if value else None
            if k < 0.25: out, value = out + f"[{R.randint(-n - 1, n)}]", value[R.randrange(n)] if n else None
            elif k < 0.45: out, value = out + "[*]", first
            elif k < 0.58: out, value = out + "[]", first[0] if isinstance(first, list) and first else first
            elif k < 0.75: out, value = out + f"[{bound(n)}:{bound(n)}{R.choice(['', ':', ':1', ':2', ':-1', ':-2', ':-1', ':0'])}]", first
            elif depth > 0: out, value = out + "[?" + condition(R.choice(value) if value else None, depth - 1) + "]", first
        elif R.random() < 0.1: out += dot + R.choice(["a", "*", "[0]" if not dot else "b"])
        else: break
    return out or "@"

def condition(value, depth):
    k = R.random()
    if depth > 0 and k < 0.25: return condition(value, depth - 1) + R.choice([" && ", " || ", "||"]) + condition(value, depth - 1)
    if k < 0.32: return "!" + R.choice([path(value, 0), "(" + condition(value, depth - 1) + ")"])
    if k < 0.42: return expression(value, depth - 1)
    left = path(value, 0)
    found = look(left, value)
    right = found if R.random() < 0.4 else number() if isinstance(found, (int, float)) and R.random() < 0.8 else string() if isinstance(found, str) and R.random() < 0.8 else scalar()
    return left + R.choice([" == ", " != ", " < ", " <= ", " > ", " >= ", "==", ">"]) + (literal(right) if R.random() < 0.85 else path(value, 0))

def select(value, depth):
    items = [expression(value, depth) for _ in range(R.randint(1, 3))]
    if R.random() < 0.5: return "[" + ", ".join(items) + "]"
    return "{" + ", ".join(name(R.choice(KEYS)) + ": " + i for i in items) + "}"

TYPES = {"number": lambda v: type(v) in (int, float), "string": lambda v: type(v) is str, "array": lambda v: type(v) is list, "object": lambda v: type(v) is dict,
         "numbers": lambda v: type(v) is list and all(type(x) in (int, float) for x in v), "strings": lambda v: type(v) is list and all(type(x) is str for x in v), "any": lambda v: True}
MAKE = {"number": number, "string": string, "array": lambda: [tree(1) for _ in range(3)], "object": lambda: {R.choice(KEYS): scalar() for _ in range(3)},
        "numbers": lambda: [number() for _ in range(R.randint(0, 5))], "strings": lambda: [string() for _ in range(R.randint(0, 5))], "any": scalar}
CALLS = {"abs": ["number"], "avg": ["numbers"], "ceil": ["number"], "contains": ["array string", "any"], "ends_with": ["string", "string"], "floor": ["number"],
         "join": ["string", "strings"], "keys": ["object"], "length": ["array string object"], "map": ["&", "array"], "max": ["numbers strings"], "max_by": ["array", "&"],
         "merge": ["object", "object"], "min": ["numbers strings"], "min_by": ["array", "&"], "not_null": ["any", "any"], "reverse": ["array string"], "sort": ["numbers strings"],
         "sort_by": ["array", "&"], "starts_with": ["string", "string"], "sum": ["numbers"], "to_array": ["any"], "to_number": ["any"], "to_string": ["any"], "type": ["any"], "values": ["object"]}

def typed(value, kind, depth):
    if R.random() > 0.04:
        for _ in range(8):
            e = path(value, depth) if R.random() < 0.7 else expression(value, depth)
            found = look(e, value)
            if found is not None and TYPES[kind](found): return e, found
        found = MAKE[kind]()
        return literal(found), found
    return R.choice(["", "", "", "&"]) + expression(value, depth), None

def call(value, depth):
    function = R.choice(list(CALLS))
    args, found = [], None
    for kind in CALLS[function]:
        if kind != "&":
            e, found = typed(value, R.choice(kind.split()), depth - 1)
            args.append(e)
    if "&" in CALLS[function]:
        element = found[0] if isinstance(found, list) and found else None
        args.insert(CALLS[function].index("&"), "&" + R.choice([path(element, 0), expression(element, depth - 1)]))
    k = R.random()
    if k < 0.01: function = R.choice(["foo", "Length", "to_str"])
    elif k < 0.02: args.append("@")
    elif k < 0.03: args.pop()
    return function + "(" + ", ".join(args) + ")"

def expression(value, depth=3):
    k = R.random()
    if depth <= 0 or k < 0.30: return path(value, depth) if R.random() < 0.9 else literal(scalar())
    if k < 0.65: return call(value, depth)
    if k < 0.75:
        left = expression(value, depth - 1)
        return left + R.choice([" | ", "|"]) + expression(look(left, value), depth - 1)
    if k < 0.82: return select(value, depth - 1)
    if k < 0.90: return condition(value, depth)
    if k < 0.94:
        left = path(value, depth)
        found = look("(" + left + ")", value)
        return "(" + left + ")" + ("[0]" if isinstance(found, list) else "." + path(found, 0) if isinstance(found, dict) else "")
    if k < 0.97: return expression(value, depth - 1) + R.choice([" || ", " && "]) + expression(value, depth - 1)
    return literal(tree(2))

def damage(e):
    """Change one to three characters. Some of the results are still correct expressions."""
    for _ in range(R.randint(1, 3)):
        i = R.randint(0, len(e))
        e = R.choice([e[:i], e[:i] + e[i + 1:], e[:i] + R.choice(list(" .*[](){}|&!=<>,:@'\"`-0a\\é#") + ["[*]", "[]", "[?", "||", "&&"]) + e[i:]])
    return e

pairs, seen = [], set()
while len(pairs) < COUNT:
    document = tree(4)
    e = expression(document)
    if R.random() < 0.08: e = damage(e)
    key = json.dumps([e, document])
    if key not in seen:
        seen.add(key)
        pairs.append([e, document])

answers = blood(pairs)
if len(answers) != COUNT:
    sys.exit(f"the Blood program wrote {len(answers)} lines for {COUNT} pairs")
labels, excluded, different = collections.Counter(), collections.Counter(), 0
for (e, document), got in zip(pairs, answers):
    want, label = original(e, document)
    if want != got and flags and got == "invalid-type":
        excluded[" + ".join(sorted(flags))] += 1
        continue
    labels[label] += 1
    if want != got:
        different += 1
        if different <= 15: print("DIFFERENT", json.dumps([e, document], ensure_ascii=False)[:600], "\n  original:", want[:300], "\n  Blood:   ", got[:300])

# The differences that remain, each with one example: expression, document, the original, Blood.
KNOWN = [
    ("merge(@, '')", {}, "{}", "invalid-type"),  # Python's dict.update accepts an empty string or a list of pairs
    ("to_number('\u0663')", 0, "3", "null"),  # a digit that is not ASCII
    ("to_number(@)", "9" * 5000, "Infinity", "9" * 5000),  # Python's int() stops at 4300 digits
    ("[to_number('nan')] == [to_number('nan')]", 0, "false", "true"),  # Python compares addresses before values
    ("@", "\ud800", '"\\ud800"', '"\\ufffd"'),  # half of a UTF-16 pair cannot be in a Blood str
    ("a" + ".a" * 500, {}, "null", "syntax-error"),  # more than 500 levels
    ("@", json.loads("[" * 300 + "]" * 300), "[" * 300 + "]" * 300, "invalid-json"),  # more than 256 levels
]
for (e, document, want, blood_wants), got in zip(KNOWN, blood([k[:2] for k in KNOWN])):
    if (original(e, document)[0], got) != (want, blood_wants): sys.exit(f"the list of known differences is wrong: {e[:60]} {got[:60]}")
    print(f"  known difference: {e[:40]} on {json.dumps(document)[:20]}: the original gives {want[:20]}, Blood gives {blood_wants[:20]}")
print("  the original gives:", ", ".join(f"{n} {label}" for label, n in labels.most_common()))
print("  excluded:", dict(excluded) or "none")
print("  functions used:", len({f for e, _ in pairs for f in CALLS if f + "(" in e}), "of", len(CALLS))
print(f"{COUNT} random pairs, seed {sys.argv[3] if len(sys.argv) > 3 else 20260108}: {sum(labels.values()) - different} the same, {different} different, {sum(excluded.values())} excluded")
sys.exit(different != 0)
