#!/usr/bin/env python3
"""The decisions of a table-page run (tools/table_run.py), and what the workflow file must keep.

  - the order of the submissions: rotated by the run number, every one first in some run
  - may-start: inside the time, outside it, and one submission a run with ONE=yes
  - isolate, in a repository of its own: several entered, one entered and at fault (NOT_APPLIED.md, the tree put
    back, its comment changed), main at fault, nothing entered
  - table-page.yml: no comment on a pull request before the push, every loop asks may-start, runs queue

Usage: test_table_run.py. Standard library only, a few seconds.
"""
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import table_run as tr  # noqa: E402

RESULT = {True: 0, False: 0}


def check(ok, name):
    RESULT[bool(ok)] += 1
    print("%s %s" % ("PASS" if ok else "FAIL", name), flush=True)


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    open(path, "w").write(text)


def git(*a):
    subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x"] + list(a), check=True)


def main():
    abc = ["a", "b", "c"]
    check({tr.order(abc, n)[0] for n in range(3)} == set(abc) and sorted(tr.order(abc, 7)) == abc and tr.order([], 4) == [],
          "every submission comes first in some run, and none is lost")
    with tempfile.TemporaryDirectory(prefix="catr-") as T:
        os.chdir(T)
        os.environ["RUNNER_TEMP"] = os.path.join(T, "rt")
        os.environ["RUN_START"] = str(int(time.time()) - 30 * 60)
        os.environ["ONE"] = "no"
        check(tr.may_start(60) and not tr.may_start(20), "a run starts submissions until its time is up, and not after")
        write("applied_con.txt", "x\n")
        check(tr.may_start(60), "several submissions a run")
        os.environ["ONE"] = "yes"
        check(not tr.may_start(60), "ONE=yes: one submission a run")
        os.remove("applied_con.txt")
        check(tr.may_start(60), "ONE=yes: the first one starts")
        os.environ["ONE"] = "no"

        write("table/rows.txt", "rows\n")
        write("submissions/bad/claims.csv", "c\n")
        git("init", "-q")
        git("add", "-A")
        git("commit", "-qm", "base")

        def state(applied):
            git("checkout", "-q", "--", ".")
            for p in ("submissions/bad/NOT_APPLIED.md",):
                if os.path.exists(p):
                    os.remove(p)
            write("table/rows.txt", "rows\nbad row\n")
            write("table/arrays/new.txt", "0 1\n")
            write("applied.txt", applied)
            write("queued.txt", "bad-exact\n")
            write("rt/comments/12.bad.md", "Merged and added to the table")
            write("check.log", "something\nPROBLEM  the rows disagree\n")

        def table():
            return open("table/rows.txt").read(), os.path.exists("table/arrays/new.txt")
        state("bad\ngood\n")
        check(tr.isolate("check.log", "HEAD", lambda b: True) == tr.SEVERAL and table() == ("rows\nbad row\n", True)
              and not os.path.exists("submissions/bad/NOT_APPLIED.md"), "several entered: one at a time next, nobody is refused")
        state("bad\n")
        rc = tr.isolate("check.log", "HEAD", lambda b: True)
        note = open("submissions/bad/NOT_APPLIED.md").read() if os.path.exists("submissions/bad/NOT_APPLIED.md") else ""
        check(rc == tr.REFUSED and table() == ("rows\n", False) and "PROBLEM  the rows disagree" in note
              and open("queued.txt").read() == "" and tr.entered() == [], "the one at fault is refused, the table is put back")
        check("not added" in open("rt/comments/12.bad.md").read(), "and its pull request is told so")
        state("bad\n")
        check(tr.isolate("check.log", "HEAD", lambda b: False) == tr.MAIN and not os.path.exists("submissions/bad/NOT_APPLIED.md"),
              "main does not pass either: the submission is not blamed")
        state("")
        check(tr.isolate("check.log", "HEAD", lambda b: True) == tr.MAIN, "nothing entered: main is at fault")
        os.chdir(ROOT)

    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "table"))
        os.makedirs(os.path.join(d, "submissions", "a.b"))
        for n in ("claims.csv", "certificates.csv", "HOW.md"):
            open(os.path.join(d, "submissions", "a.b", n), "w").close()
        got = []
        for text in ("x\n", "from submissions/a.b/certificates.csv; more\n",
                     "from submissions/a.b/certificates.csv; submission a.b-2; submission aXb;\n",
                     "from submissions/a.b/certificates.csv; submission a.b; more\n"):
            with open(os.path.join(d, "table", "ca_table.csv"), "w") as f:
                f.write(text)
            os.chdir(d)
            got.append(tr.part("a.b"))
            os.chdir(ROOT)
        check(got == ["certificates", "claims", "claims", ""],
              "a folder with certificates and claims: one after the other, then nothing (%s)" % got)

    y = open(os.path.join(ROOT, ".github", "workflows", "table-page.yml"), encoding="utf-8").read()
    site = open(os.path.join(ROOT, ".github", "workflows", "site.yml"), encoding="utf-8").read()
    check("gh workflow run site.yml" in y and "workflow_run" not in site,
          "every successful table run starts the website build itself (a bot-started run sends no workflow_run)")
    check(y.count("gh pr comment") == 1 and y.index("gh pr comment") > y.index("git push"),
          "table-page.yml comments on a pull request only after the push")
    loops = len(re.findall(r"^          for slug in \$(?:slugs|pending); do$", y, re.M))
    check(loops == 5 and y.count("table_run.py may-start") == loops, "each of its %d loops asks before it starts a submission" % loops)
    check("queue: max" in y and "cancel-in-progress: true" not in y, "its runs queue, none is cancelled")
    print("\n%d passed, %d failed" % (RESULT[True], RESULT[False]))
    return 1 if RESULT[False] else 0


if __name__ == "__main__":
    sys.exit(main())
