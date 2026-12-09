#!/usr/bin/env python3
"""intake - check each merged submission in a job of its own, keep the result, and find it again when saving.

Since 2026-12-09 (living_table INTAKE_DESIGN items 1 and 2). Before, Table page (table-page.yml) checked every waiting
submission inside the one job that also saves the table, so one failure, or a run out of time, threw away hours of
checking, and the same arrays were checked again run after run. Now:

  submission-check.yml  after a merge (or by hand for one slug), one job per submission runs
                          intake.py check SLUG --out DIR
                        which checks the parts of the folder not yet in the table (claims.csv, constructions.csv) with
                        the checkers of this commit in --verify-only mode, writes nothing to the repository, and keeps
                        the verdicts as the artifact kept-SLUG: result.json (the folder hash, the commit, one entry per
                        part) beside the checkers' own kept files.
  table-page.yml        for each submission to enter, asks
                          intake.py find SLUG --part PART --dest DIR
                        and enters it with the kept verdicts (--kept, --require-kept): nothing slow is run again.

A kept result counts only when (1) it was made by submission-check.yml on main of this repository, started by a push or
by hand (never a pull request: a pull request runs its own copy of the workflows), the trust rule of certificate-check.yml;
(2) its commit holds the folder's last change, NOT_APPLIED.md included, so that deleting NOT_APPLIED.md to try again
asks for a new check; (3) the folder hash it records is the folder's hash now; (4) the part was checked to the end.

  intake.py hash SLUG
        the folder hash: sha256 over the sorted list of (path, sha256 of the file) of submissions/SLUG, NOT_APPLIED.md left out
  intake.py parts SLUG
        the parts that the check job checks: claims and constructions whose rows are not in the table, no NOT_APPLIED.md
  intake.py check SLUG --out DIR [--threads N --budget-minutes M]
        the check job. Exit 0 when every part was checked to the end (verdicts kept, pass or fail), 5 when the machine
        was at fault (the job fails, and is tried again), 2 on a usage error
  intake.py find SLUG --part PART --dest DIR [--repo OWNER/NAME] [--start]
        the save step. Prints one line:
          kept RUN          the kept result of run RUN is in DIR
          wait WHY          no usable kept result: a check is running, or (--start) one was started now
          give-up WHY       the check of this folder failed MAX_TRIES times since its last change; the run turns red
        Exit 0 always (but 2 on a usage error).

Uses git and the gh command line (GH_TOKEN). Standard library only.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
FORMAT = "intake-kept-1"
WORKFLOW = ".github/workflows/submission-check.yml"
MAX_TRIES = 3
SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,200}$")
PARTS = {
    # part: (file in the folder, the mark of its rows in table/ca_table.csv, the kept file in the result)
    "claims": ("claims.csv", None, "claims.json"),
    "constructions": ("constructions.csv", "submissions/%s/constructions.csv", "constructions"),
}


def folder_hash(slug, root=REPO):
    base = os.path.join(root, "submissions", slug)
    items = []
    for d, dirs, files in os.walk(base):
        dirs.sort()
        for n in sorted(files):
            p = os.path.join(d, n)
            rel = os.path.relpath(p, base).replace(os.sep, "/")
            if rel == "NOT_APPLIED.md":
                continue
            h = hashlib.sha256()
            if os.path.islink(p):
                h.update(b"link:" + os.readlink(p).encode())
            else:
                with open(p, "rb") as f:
                    for b in iter(lambda: f.read(1 << 20), b""):
                        h.update(b)
            items.append("%s\0%s\n" % (rel, h.hexdigest()))
    return hashlib.sha256("".join(sorted(items)).encode("utf-8")).hexdigest()


def in_table(slug, part, root=REPO):
    text = open(os.path.join(root, "table", "ca_table.csv"), encoding="utf-8").read()
    if part == "claims":
        return re.search("submission " + re.escape(slug) + '[;,"]', text) is not None
    return (PARTS[part][1] % slug) in text


def parts(slug, root=REPO):
    sub = os.path.join(root, "submissions", slug)
    if not SAFE.match(slug) or slug == "example" or not os.path.isdir(sub) or os.path.exists(os.path.join(sub, "NOT_APPLIED.md")):
        return []
    return [p for p, (f, _, _) in PARTS.items() if os.path.isfile(os.path.join(sub, f)) and not in_table(slug, p, root)]


def git(*args, root=REPO):
    return subprocess.run(["git"] + list(args), cwd=root, check=True, stdout=subprocess.PIPE,
                          universal_newlines=True).stdout.strip()


def last_change(slug, root=REPO):
    """the last commit that changed submissions/SLUG, NOT_APPLIED.md included"""
    return git("log", "-1", "--format=%H", "--", "submissions/%s" % slug, root=root)


# ---------------------------------------------------------------------------
# the check job
# ---------------------------------------------------------------------------

def check(slug, out, threads, budget, root=REPO, run=subprocess.run):
    os.makedirs(out, exist_ok=True)
    todo = parts(slug, root)
    res = dict(format=FORMAT, slug=slug, folder_hash=folder_hash(slug, root), sha=git("rev-parse", "HEAD", root=root),
               last_change=last_change(slug, root), started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               parts={})
    cav = os.path.join(root, "ca_verify")
    sub = os.path.join(root, "submissions", slug)
    for p in todo:
        if p == "claims":
            cmd = [sys.executable, os.path.join(root, "tools", "check_submission.py"), sub, "--verify-only",
                   "--keep-out", os.path.join(out, "claims.json"), "--table-dir", os.path.join(root, "table"),
                   "--ca-verify", cav, "--threads", str(threads), "--budget-minutes", str(budget),
                   "--out", os.path.join(out, "report-claims")]
        else:
            cmd = [sys.executable, os.path.join(root, "tools", "check_constructions.py"), sub, "--verify-only",
                   "--keep-out", os.path.join(out, "constructions"), "--table-dir", os.path.join(root, "table"),
                   "--ca-verify", cav, "--threads", str(threads), "--out", os.path.join(out, "report-constructions")]
        t0 = time.time()
        rc = run(cmd, cwd=root).returncode
        res["parts"][p] = dict(rc=rc, complete=rc == 0, seconds=round(time.time() - t0, 1))
    res["complete"] = bool(todo) and all(x["complete"] for x in res["parts"].values())
    # the folder must not have changed under the check (it is read from the checkout, so it cannot; a guard)
    if folder_hash(slug, root) != res["folder_hash"]:
        res["complete"] = False
    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, sort_keys=True)
        f.write("\n")
    print("%s: %s" % (slug, ", ".join("%s rc %d" % (p, x["rc"]) for p, x in res["parts"].items()) or "nothing to check"))
    if not todo:
        return 0
    return 0 if res["complete"] else 5


# ---------------------------------------------------------------------------
# the save step: find a usable kept result
# ---------------------------------------------------------------------------

class GitHub:
    """the few calls find needs; replaced by a stub in the tests"""

    def __init__(self, repo):
        self.repo = repo

    def api(self, path):
        r = subprocess.run(["gh", "api", "repos/%s/%s" % (self.repo, path)], stdout=subprocess.PIPE,
                           universal_newlines=True)
        if r.returncode:
            raise RuntimeError("gh api %s failed" % path)
        return json.loads(r.stdout)

    def artifacts(self, name):
        return self.api("actions/artifacts?name=%s&per_page=50" % name).get("artifacts", [])

    def run(self, run_id):
        return self.api("actions/runs/%s" % run_id)

    def runs(self):
        return self.api("actions/workflows/submission-check.yml/runs?branch=main&per_page=50").get("workflow_runs", [])

    def jobs(self, run_id):
        return self.api("actions/runs/%s/jobs?per_page=100" % run_id).get("jobs", [])

    def download(self, run_id, name, dest):
        return subprocess.run(["gh", "run", "download", str(run_id), "--repo", self.repo, "-n", name, "-D", dest],
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0

    def start(self, slug):
        return subprocess.run(["gh", "workflow", "run", "submission-check.yml", "--repo", self.repo, "--ref", "main",
                               "-f", "slug=%s" % slug]).returncode == 0


def trusted(run, repo):
    """made by submission-check.yml of main of this repository, from a push or by hand"""
    return (run.get("path") == WORKFLOW and run.get("event") in ("push", "workflow_dispatch")
            and run.get("head_branch") == "main"
            and (run.get("head_repository") or {}).get("full_name") == repo)


def holds(sha, commit, root=REPO):
    """the run's commit holds the folder's last change"""
    return subprocess.run(["git", "merge-base", "--is-ancestor", commit, sha], cwd=root,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0


def check_job(jobs, slug):
    """the job of this slug in a run of submission-check.yml (its name is "check SLUG")"""
    for j in jobs:
        if j.get("name") == "check %s" % slug:
            return j
    return None


def find(slug, part, dest, gh, root=REPO, start=False, newer_than=0):
    repo = gh.repo
    want = folder_hash(slug, root)
    last = last_change(slug, root)
    arts = sorted(gh.artifacts("kept-%s" % slug), key=lambda a: -int((a.get("workflow_run") or {}).get("id") or 0))
    for art in arts:
        if art.get("expired"):
            continue
        rid = (art.get("workflow_run") or {}).get("id")
        if not rid or int(rid) <= newer_than:
            continue
        run = gh.run(rid)
        if not trusted(run, repo) or not holds(run.get("head_sha", ""), last, root):
            continue
        # one run checks several submissions: their results go to folders of their own (found in the lock test,
        # 2026-12-09: a shared folder per run made the second submission read the first one's result)
        d = os.path.join(dest, slug, str(rid))
        if not os.path.isdir(d) and not gh.download(rid, "kept-%s" % slug, d):
            continue
        try:
            res = json.load(open(os.path.join(d, "result.json"), encoding="utf-8"))
        except (OSError, ValueError):
            continue
        x = (res.get("parts") or {}).get(part)
        if (res.get("format") == FORMAT and res.get("slug") == slug and res.get("folder_hash") == want
                and x and x.get("complete")):
            return "kept %s" % rid, d
    # none: is one running, how often has it failed since the folder last changed?
    failed = 0
    for run in gh.runs():
        if not trusted(run, repo) or not holds(run.get("head_sha", ""), last, root):
            continue
        if run.get("status") != "completed":
            job = check_job(gh.jobs(run["id"]), slug)
            # a push run lists its jobs only once its find job is done; until then it may cover this slug
            if job is None and run.get("event") == "push" and not any(
                    j.get("name") == "find" and j.get("status") == "completed" for j in gh.jobs(run["id"])):
                return "wait a check run (%s) has not yet said which submissions it checks" % run["id"], None
            if job is not None and job.get("status") != "completed":
                return "wait its check is running (run %s)" % run["id"], None
            continue
        job = check_job(gh.jobs(run["id"]), slug)
        if job is not None and job.get("conclusion") in ("failure", "timed_out", "cancelled"):
            failed += 1
    if failed >= MAX_TRIES:
        return ("give-up the check of this folder failed %d times since its last change (%s); see the runs of "
                "submission-check.yml, fix the cause, then start it again (Run workflow, slug %s)" % (failed, last[:7], slug)), None
    if start:
        if gh.start(slug):
            return "wait no kept check of its current files; a check was started now (try %d of %d)" % (failed + 1, MAX_TRIES), None
        return "wait no kept check of its current files, and starting one failed; start submission-check.yml by hand", None
    return "wait no kept check of its current files", None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("hash").add_argument("slug")
    sub.add_parser("parts").add_argument("slug")
    c = sub.add_parser("check")
    c.add_argument("slug")
    c.add_argument("--out", required=True)
    c.add_argument("--threads", type=int, default=2)
    c.add_argument("--budget-minutes", type=float, default=15.0)
    f = sub.add_parser("find")
    f.add_argument("slug")
    f.add_argument("--part", required=True, choices=sorted(PARTS))
    f.add_argument("--dest", required=True)
    f.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
    f.add_argument("--start", action="store_true", help="start a check when none is kept or running")
    f.add_argument("--newer-than", type=int, default=0, metavar="RUN",
                   help="only a result of a later run: the one of RUN lacked a verdict the save step needed (the table "
                        "changed between the check and the save), so the folder is checked again on the newest main")
    a = ap.parse_args(argv)
    if not SAFE.match(a.slug) or a.slug == "example":
        print("bad slug %r" % a.slug, file=sys.stderr)
        return 2
    if a.cmd == "hash":
        print(folder_hash(a.slug))
        return 0
    if a.cmd == "parts":
        print(" ".join(parts(a.slug)))
        return 0
    if a.cmd == "check":
        return check(a.slug, a.out, a.threads, a.budget_minutes)
    if not a.repo:
        print("--repo or GITHUB_REPOSITORY is needed", file=sys.stderr)
        return 2
    line, d = find(a.slug, a.part, a.dest, GitHub(a.repo), start=a.start, newer_than=a.newer_than)
    if d:
        line += " " + d
    print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
