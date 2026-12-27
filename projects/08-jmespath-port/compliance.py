"""Run the original runner (bin/jp-compliance) on one program: compliance.py JMESPATH_DIR PROGRAM...
The runner is from Python 2 and stops with a TypeError on Python 3, because it writes text to a byte pipe.
This file opens the pipe in text mode, and counts. The test files and the comparisons are the original ones."""
import collections, contextlib, functools, importlib.machinery, importlib.util, io, os, subprocess, sys

root, exe = sys.argv[1], sys.argv[2:]
loader = importlib.machinery.SourceFileLoader("jp_compliance", os.path.join(root, "bin", "jp-compliance"))
original = importlib.util.module_from_spec(importlib.util.spec_from_loader("jp_compliance", loader))
sys.dont_write_bytecode = True
loader.exec_module(original)
original.subprocess = type("Text", (), {"PIPE": subprocess.PIPE, "Popen": functools.partial(subprocess.Popen, encoding="utf8")})

counts = collections.defaultdict(collections.Counter)

class Runner(original.ComplianceTestRunner):
    def _run_test(self, case):
        name = os.path.basename(self.test_dir) + "/" + case["category"]
        if "result" not in case and "error" not in case:
            counts[name]["skipped"] += 1  # a "bench" case: it has no expected value
            return
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                super()._run_test(case)
            except ValueError as e:  # the program wrote no JSON
                print("FAIL", name, case["group_number"], case["test_number"], case["expression"], e)
        ok = out.getvalue() == "."
        counts[name]["passed" if ok else "failed"] += 1
        if not ok and sum(c["failed"] for c in counts.values()) <= 10:
            print(out.getvalue().strip(), file=sys.stderr)

for folder in ["compliance", "legacy"]:
    Runner(" ".join(exe), None, os.path.join(root, "tests", folder)).run_tests()
total = sum(counts.values(), collections.Counter())
for name in sorted(counts):
    print(" ", name, dict(counts[name]))
print(f"{total.total()} compliance cases: {total['passed']} passed, {total['failed']} failed, {total['skipped']} skipped")
sys.exit(total["failed"] != 0 or total["passed"] == 0)
