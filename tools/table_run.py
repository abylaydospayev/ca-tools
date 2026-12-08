#!/usr/bin/env python3
"""table_run - the decisions of a run of .github/workflows/table-page.yml, kept here so that they can be tested.

  table_run.py order < slugs
        the submissions (one or more per line) in the order this run takes them: rotated by GITHUB_RUN_NUMBER, so
        that no submission is always last, and one that never finishes cannot hold up the others for good.
  table_run.py may-start --minutes M
        exit 0 when a run may start entering another submission: it has been going for less than M minutes
        (RUN_START, seconds), and, when ONE is "yes", it has not entered one yet (applied*.txt). Otherwise exit 1;
        the submission is left for the next run. A run therefore commits after about an hour, whatever waits.
  table_run.py part SLUG
        the part of submissions/SLUG that certificate-check.yml has to check next: the first of certificates, upgrade,
        external and claims whose file is there and whose rows are not in table/ca_table.csv yet. Nothing when all are.
        A folder may hold several; each is entered by its own step of table-page.yml.
  table_run.py isolate --log FILE --base REV
        after the final check failed with what this run entered (applied*.txt): which submission is at fault?
          exit 10  several were entered: enter them one at a time (a run with ONE=yes), so that one at fault cannot
                   keep the others out
          exit 12  one was entered, and main passes the check without it: the working tree is put back, the
                   submission gets NOT_APPLIED.md with the problems in FILE, and is not tried again
          exit 11  nothing was entered, or main does not pass without it either: main is at fault, not a submission

Standard library only.
"""
import argparse
import glob
import os
import re
import subprocess
import sys
import time

SEVERAL, MAIN, REFUSED = 10, 11, 12


def order(slugs, run_number):
    if not slugs:
        return []
    i = run_number % len(slugs)
    return slugs[i:] + slugs[:i]


def entered():
    out = []
    for name in ("applied.txt", "applied_cert.txt", "applied_up.txt", "applied_con.txt"):
        if os.path.isfile(name):
            out += open(name, encoding="utf-8").read().split()
    return sorted(set(out))


def may_start(minutes, now=None):
    if os.environ.get("ONE") == "yes" and entered():
        return False
    start = float(os.environ.get("RUN_START") or 0)
    return not start or (now or time.time()) - start < minutes * 60


def part(slug, table="table/ca_table.csv"):
    text = open(table, encoding="utf-8").read()
    for name, mark in (("certificates", re.escape("submissions/%s/certificates.csv" % slug)),
                       ("upgrade", re.escape("requested in submissions/%s by" % slug)),
                       ("external", re.escape("from submissions/%s/external.csv" % slug)),
                       ("claims", "submission " + re.escape(slug) + '[;,"]')):
        if os.path.isfile(os.path.join("submissions", slug, name + ".csv")) and not re.search(mark, text):
            return name
    return ""


def git(*args):
    return subprocess.run(["git"] + list(args), check=True, stdout=subprocess.PIPE).stdout


def main_passes(base):
    return subprocess.run([sys.executable, "tools/consistency.py", "--check", "--pr", "--guarantee-warn", "--no-proofs",
                           "--base", base]).returncode == 0


def isolate(log, base, passes=main_passes):
    slugs = entered()
    if len(slugs) > 1:
        print("::error::the check failed with %d submissions entered; they are entered one at a time next: %s"
              % (len(slugs), " ".join(slugs)))
        return SEVERAL
    if not slugs:
        print("::error::the check failed with no submission entered: main itself does not pass")
        return MAIN
    problems = [x.strip() for x in open(log, encoding="utf-8", errors="replace") if x.startswith("PROBLEM")]
    git("checkout", "-q", "--", ".")
    git("clean", "-fdq", "--", "table", "submissions", "docs")
    if not passes(base):
        print("::error::main does not pass the check without %s either: main itself is at fault" % slugs[0])
        return MAIN
    with open(os.path.join("submissions", slugs[0], "NOT_APPLIED.md"), "w", encoding="utf-8") as f:
        f.write("# Not added to the table\n\nIts arrays passed, but with its rows the table does not pass "
                "tools/consistency.py. Delete this file to try again.\n\n" +
                ("\n".join("- " + p for p in problems[:40]) or "- the self-test of table/arrays failed") + "\n")
    for p in glob.glob("applied*.txt") + ["queued.txt"]:
        if os.path.isfile(p):
            open(p, "w").close()
    note = os.path.join(os.environ.get("RUNNER_TEMP") or ".", "comments")
    for p in glob.glob(os.path.join(note, "*." + glob.escape(slugs[0]) + ".md")):
        with open(p, "w", encoding="utf-8") as f:
            f.write("Merged, but not added to the table: the arrays of `%s` passed, but with its rows the table "
                    "does not pass its own checks. The maintainer will look at it.\n" % slugs[0])
    print("::warning::%s is not added to the table; main passes without it" % slugs[0])
    return REFUSED


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("order")
    sub.add_parser("may-start").add_argument("--minutes", type=float, required=True)
    sub.add_parser("part").add_argument("slug")
    p = sub.add_parser("isolate")
    p.add_argument("--log", required=True)
    p.add_argument("--base", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "order":
        print(" ".join(order(sys.stdin.read().split(), int(os.environ.get("GITHUB_RUN_NUMBER") or 0))))
        return 0
    if a.cmd == "part":
        print(part(a.slug))
        return 0
    if a.cmd == "may-start":
        return 0 if may_start(a.minutes) else 1
    return isolate(a.log, a.base)


if __name__ == "__main__":
    sys.exit(main())
