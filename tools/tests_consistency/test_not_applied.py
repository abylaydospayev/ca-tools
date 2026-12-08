#!/usr/bin/env python3
"""The link check of consistency.py reads a submission's own documents, but not NOT_APPLIED.md, the table workflow's
report on a submission it did not enter, which names array files that would have been stored."""
import os, sys, tempfile
TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
import consistency as c

with tempfile.TemporaryDirectory() as d:
    os.chdir(d)
    os.makedirs("submissions/x")
    docs = ["submissions/x/NOT_APPLIED.md", "README.md"]
    for p in docs:
        with open(p, "w") as f:
            f.write("recorded as `table/arrays/CA_9_2_4_3.txt`\n")
    found = []
    c.tracked_markdown, c.problem = (lambda: docs), found.append
    c.check_links()
    os.chdir(TOOLS)
assert len(found) == 1 and found[0].startswith("README.md"), found
print("ok")
