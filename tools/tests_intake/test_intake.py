#!/usr/bin/env python3
"""Kept checks (tools/intake.py, --verify-only / --kept in the checkers, submission-check.yml, table-page.yml).

  - the folder hash: every file but NOT_APPLIED.md, a changed byte changes it
  - find: only a result of submission-check.yml on main of this repository from a push or by hand; only one whose commit
    holds the folder's last change (NOT_APPLIED.md included); the folder hash; a complete part; newest first;
    --newer-than; a running check means wait; three failed checks since the last change give up; --start starts one
  - check_submission.py: --verify-only writes nothing to the table and keeps pass and fail verdicts; --apply with the
    kept verdicts gives the same rows as the full check; without a verdict (--require-kept) the submission waits; a
    verdict for other dimensions, or of another slug, is not used; a kept pass does not hide a duplicate
  - check_constructions.py: the same, with the rebuilt array kept and checked by its hash; a failure that names the
    machine is not kept
  - the workflow files keep the wiring

Usage: test_intake.py. Standard library only; about a minute (it copies table/ with hard links).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import intake  # noqa: E402
import check_constructions as ccon  # noqa: E402

RESULT = {True: 0, False: 0}
PY = sys.executable


def check(ok, name):
    RESULT[bool(ok)] += 1
    print("%s %s" % ("PASS" if ok else "FAIL", name), flush=True)


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def git(cwd, *a):
    return subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x"] + list(a), cwd=cwd, check=True,
                          stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()


# ---------------------------------------------------------------------------
# find, against a stub of GitHub
# ---------------------------------------------------------------------------

class Stub:
    def __init__(self, repo, root):
        self.repo, self.root = repo, root
        self.arts, self.runs_, self.jobs_, self.files, self.started = [], [], {}, {}, []

    def add(self, rid, sha, result=None, path=intake.WORKFLOW, event="push", branch="main", full=None, status="completed",
            job=None):
        self.runs_.append(dict(id=rid, head_sha=sha, path=path, event=event, head_branch=branch, status=status,
                               head_repository=dict(full_name=full or self.repo)))
        if result is not None:
            self.arts.append(dict(workflow_run=dict(id=rid), expired=False))
            self.files[rid] = result
        self.jobs_[rid] = [dict(name="find", status="completed")] + ([job] if job else [])

    def artifacts(self, name):
        return list(self.arts)

    def run(self, rid):
        return [r for r in self.runs_ if r["id"] == rid][0]

    def runs(self):
        return list(reversed(self.runs_))

    def jobs(self, rid):
        return self.jobs_.get(rid, [])

    def download(self, rid, name, dest):
        os.makedirs(dest, exist_ok=True)
        write(os.path.join(dest, "result.json"), json.dumps(self.files[rid]))
        return True

    def start(self, slug):
        self.started.append(slug)
        return True


def test_find():
    with tempfile.TemporaryDirectory(prefix="caint-") as T:
        R = os.path.join(T, "repo")
        os.makedirs(R)
        git(R, "init", "-q")
        write(os.path.join(R, "table", "ca_table.csv"), "t,v\n")
        write(os.path.join(R, "submissions", "s1", "claims.csv"), "a\n")
        write(os.path.join(R, "submissions", "s1", "CA.txt"), "0 1\n")
        git(R, "add", "-A")
        git(R, "commit", "-qm", "merge s1")
        c1 = git(R, "rev-parse", "HEAD")
        h1 = intake.folder_hash("s1", R)
        write(os.path.join(R, "submissions", "s1", "NOT_APPLIED.md"), "x\n")
        check(intake.folder_hash("s1", R) == h1, "the folder hash leaves NOT_APPLIED.md out")
        check(intake.parts("s1", R) == [], "a folder with NOT_APPLIED.md has nothing to check")
        os.remove(os.path.join(R, "submissions", "s1", "NOT_APPLIED.md"))
        check(intake.parts("s1", R) == ["claims"], "a folder with claims.csv not in the table: claims")
        write(os.path.join(R, "submissions", "s1", "CA.txt"), "0 2\n")
        check(intake.folder_hash("s1", R) != h1, "a changed array changes the folder hash")
        write(os.path.join(R, "submissions", "s1", "CA.txt"), "0 1\n")

        good = dict(format=intake.FORMAT, slug="s1", folder_hash=h1, parts=dict(claims=dict(complete=True)))
        dest = os.path.join(T, "kept")

        def fresh():
            return Stub("o/ca-tools", R)

        gh = fresh()
        gh.add(10, c1, good)
        line, d = intake.find("s1", "claims", dest, gh, root=R)
        check(line == "kept 10" and d.endswith("10"), "a result of a push run on main that holds the folder: kept")
        # a second submission checked by the same run, found with the same --dest
        write(os.path.join(R, "submissions", "s2", "claims.csv"), "b\n")
        git(R, "add", "-A")
        git(R, "commit", "-qm", "merge s2")
        c2 = git(R, "rev-parse", "HEAD")
        two = fresh()
        two.add(60, c2, dict(good, slug="s2", folder_hash=intake.folder_hash("s2", R)))

        def dl(rid, name, dst):
            res = dict(good) if name == "kept-s1" else dict(good, slug="s2", folder_hash=intake.folder_hash("s2", R))
            os.makedirs(dst, exist_ok=True)
            write(os.path.join(dst, "result.json"), json.dumps(res))
            return True
        two.download = dl
        shared = os.path.join(T, "shared")
        a1 = intake.find("s1", "claims", shared, two, root=R)[0]
        a2 = intake.find("s2", "claims", shared, two, root=R)[0]
        check(a1 == "kept 60" and a2 == "kept 60", "two submissions of one run, one --dest: each finds its own result")
        for kw, what in ((dict(event="pull_request"), "a pull request run"),
                         (dict(path=".github/workflows/other.yml"), "another workflow"),
                         (dict(branch="feature"), "a run on another branch"),
                         (dict(full="someone/fork"), "a run of a fork")):
            gh = fresh()
            gh.add(11, c1, good, **kw)
            check(intake.find("s1", "claims", dest, gh, root=R)[0].startswith("wait"), "not used: " + what)
        for bad, what in ((dict(good, folder_hash="0" * 64), "another folder hash"),
                          (dict(good, slug="s2"), "another slug"),
                          (dict(good, parts=dict(claims=dict(complete=False))), "a part not checked to the end"),
                          (dict(good, parts=dict(constructions=dict(complete=True))), "a result without this part"),
                          (dict(good, format="old"), "another format")):
            gh = fresh()
            gh.add(12, c1, bad)
            check(intake.find("s1", "claims", os.path.join(T, "k%d" % len(what)), gh, root=R)[0].startswith("wait"),
                  "not used: " + what)
        gh = fresh()
        gh.add(10, c1, good)
        gh.add(13, c1, good)
        check(intake.find("s1", "claims", dest, gh, root=R)[0] == "kept 13", "the newest result first")
        check(intake.find("s1", "claims", dest, gh, root=R, newer_than=13)[0].startswith("wait"),
              "--newer-than skips the result that lacked a verdict")

        # NOT_APPLIED.md written by a save, then deleted to try again: the old result no longer counts
        write(os.path.join(R, "submissions", "s1", "NOT_APPLIED.md"), "x\n")
        git(R, "add", "-A")
        git(R, "commit", "-qm", "not applied")
        git(R, "rm", "-q", "submissions/s1/NOT_APPLIED.md")
        git(R, "commit", "-qm", "try again")
        c3 = git(R, "rev-parse", "HEAD")
        gh = fresh()
        gh.add(10, c1, good)
        check(intake.find("s1", "claims", dest, gh, root=R)[0].startswith("wait"),
              "deleting NOT_APPLIED.md asks for a new check (a result made before it is not used)")
        gh.add(14, c3, good)
        check(intake.find("s1", "claims", dest, gh, root=R)[0] == "kept 14", "a result made after it is used")

        # running, failing, giving up, starting
        gh = fresh()
        gh.add(20, c3, None, status="in_progress", job=dict(name="check s1", status="in_progress"))
        check(intake.find("s1", "claims", dest, gh, root=R, start=True)[0].startswith("wait its check is running")
              and not gh.started, "a running check: wait, start nothing")
        gh = fresh()
        gh.add(21, c3, None, status="in_progress")
        gh.jobs_[21] = [dict(name="find", status="in_progress")]
        check(intake.find("s1", "claims", dest, gh, root=R, start=True)[0].startswith("wait a check run")
              and not gh.started, "a push run that has not listed its jobs yet: wait")
        gh = fresh()
        for i in range(2):
            gh.add(30 + i, c3, None, job=dict(name="check s1", status="completed", conclusion="failure"))
        line = intake.find("s1", "claims", dest, gh, root=R, start=True)[0]
        check(line.startswith("wait") and "try 3 of 3" in line and gh.started == ["s1"], "after two failures: try 3")
        gh.add(32, c3, None, job=dict(name="check s1", status="completed", conclusion="timed_out"))
        line = intake.find("s1", "claims", dest, gh, root=R, start=True)[0]
        check(line.startswith("give-up") and gh.started == ["s1"], "after three failures: give up, start nothing")
        gh = fresh()
        for i in range(3):
            gh.add(40 + i, c1, None, job=dict(name="check s1", status="completed", conclusion="failure"))
        check(intake.find("s1", "claims", dest, gh, root=R, start=True)[0].startswith("wait")
              and gh.started == ["s1"], "failures before the folder's last change do not count")
        gh = fresh()
        gh.add(50, c3, None, job=dict(name="check s2", status="completed", conclusion="failure"))
        gh.add(51, c3, None, job=dict(name="check s1", status="completed", conclusion="success"))
        line = intake.find("s1", "claims", dest, gh, root=R, start=True)[0]
        check("try 1 of 3" in line, "another submission's failure does not count")


# ---------------------------------------------------------------------------
# the checkers, on a copy of the real table
# ---------------------------------------------------------------------------

def table_copy(T, name):
    """a repository-shaped copy of table/ (hard links, the files that are appended to copied)"""
    r = os.path.join(T, name)
    os.makedirs(r)
    os.symlink(os.path.join(ROOT, "tools"), os.path.join(r, "tools"))
    subprocess.run(["cp", "-al", os.path.join(ROOT, "table"), os.path.join(r, "table")], check=True)
    for f in ("ca_table.csv", "MANIFEST.csv", "EXTERNAL.csv", os.path.join("constructions", "CONSTRUCTIONS.csv")):
        p = os.path.join(r, "table", f)
        if os.path.exists(p):
            os.remove(p)
            shutil.copyfile(os.path.join(ROOT, "table", f), p)
    return os.path.join(r, "table")


def oa_rows():
    rows = [(a, b, (a + b) % 3, (a + 2 * b) % 3) for a in range(3) for b in range(3)]
    rows = [tuple(reversed(r)) for r in rows]
    return [((r[0] + 1) % 3,) + r[1:] for r in rows]


def make_sub(T, slug, rows):
    d = os.path.join(T, "subs", slug)
    ex = os.path.join(ROOT, "submissions", "example")
    os.makedirs(d)
    for n in ("HOW.md", "claims.csv"):
        shutil.copyfile(os.path.join(ex, n), os.path.join(d, n))
    write(os.path.join(d, "CA_9_2_4_3.txt"), "\n".join(" ".join(map(str, r)) for r in rows) + "\n")
    return d


def cs(*a):
    return subprocess.run([PY, os.path.join(ROOT, "tools", "check_submission.py")] + list(a), stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode


def test_claims(T, cav):
    good = oa_rows()
    bad = [list(r) for r in good]
    bad[0][0] = bad[1][0]
    sp, sf = make_sub(T, "it-pass", good), make_sub(T, "it-fail", bad)
    base = ["--ca-verify", cav, "--threads", "2", "--budget-minutes", "15", "--credit-offline", "--stamp-version", "X",
            "--date", "2026-12-09"]
    before = open(os.path.join(ROOT, "table", "ca_table.csv"), "rb").read()
    rc = [cs(s, "--table-dir", os.path.join(ROOT, "table"), "--verify-only", "--keep-out", os.path.join(T, n + ".json"),
             "--out", os.path.join(T, "vo-" + n), *base) for s, n in ((sp, "pass"), (sf, "fail"))]
    check(rc == [0, 0] and open(os.path.join(ROOT, "table", "ca_table.csv"), "rb").read() == before,
          "--verify-only: exit 0 for a pass and a fail, the table untouched")
    kp = json.load(open(os.path.join(T, "pass.json")))
    kf = json.load(open(os.path.join(T, "fail.json")))
    check([v["outcome"] for v in kp["arrays"].values()] == ["pass"]
          and [v["outcome"] for v in kf["arrays"].values()] == ["fail"]
          and list(kf["arrays"].values())[0]["reason"].startswith("NOT A COVERING ARRAY"),
          "a pass and a fail are kept, with the reason")
    for name, s, kept, want in (("pass", sp, "pass", 0), ("fail", sf, "fail", 1)):
        ta, tb = table_copy(T, "a-" + name), table_copy(T, "b-" + name)
        r1 = cs(s, "--table-dir", ta, "--apply", "--pr", "main", "--out", os.path.join(T, "o1-" + name), *base)
        r2 = cs(s, "--table-dir", tb, "--apply", "--pr", "main", "--kept", os.path.join(T, kept + ".json"),
                "--require-kept", "--out", os.path.join(T, "o2-" + name), *base)
        same = all(open(os.path.join(ta, f), "rb").read() == open(os.path.join(tb, f), "rb").read()
                   for f in ("ca_table.csv", "MANIFEST.csv"))
        check(r1 == r2 == want and same, "%s: the kept verdict enters the same rows as the full check" % name)
    tb = os.path.join(T, "b-pass")
    check(cs(sp, "--table-dir", os.path.join(tb, "table"), "--apply", "--pr", "main", "--kept",
             os.path.join(T, "pass.json"), "--require-kept", "--out", os.path.join(T, "o3"), *base) == 1,
          "a kept pass does not hide a duplicate: the table is checked again")
    tc = table_copy(T, "c")
    check(cs(sp, "--table-dir", tc, "--apply", "--pr", "main", "--require-kept", "--out", os.path.join(T, "o4"), *base) == 4
          and b"it-pass" not in open(os.path.join(tc, "ca_table.csv"), "rb").read(),
          "--require-kept without a verdict: the submission waits (4), nothing entered")
    other = dict(kp, arrays={k: dict(v, N=8) for k, v in kp["arrays"].items()})
    write(os.path.join(T, "other.json"), json.dumps(other))
    check(cs(sp, "--table-dir", tc, "--apply", "--pr", "main", "--kept", os.path.join(T, "other.json"), "--require-kept",
             "--out", os.path.join(T, "o5"), *base) == 4, "a verdict kept for other dimensions is not used")
    check(cs(sf, "--table-dir", tc, "--apply", "--pr", "main", "--kept", os.path.join(T, "pass.json"),
             "--out", os.path.join(T, "o6"), *base) not in (0, 4), "a kept file of another submission is refused")
    check(cs(sp, "--table-dir", tc, "--verify-only", "--apply", "--out", os.path.join(T, "o7"), *base) == 2,
          "--verify-only does not go with --apply")


def test_constructions(T, cav):
    slug = "smolen-2026-11-engine-products-1"
    sub = os.path.join(ROOT, "submissions", slug)
    if not os.path.isdir(sub):
        check(False, "submissions/%s is needed for the construction tests" % slug)
        return
    import csv
    names = [r["stored"] for r in csv.DictReader(open(os.path.join(ROOT, "table", "constructions", "CONSTRUCTIONS.csv")))
             if r["file"].startswith(slug + "/") and r["stored"]]
    mark = "submissions/%s/constructions.csv" % slug

    def before(name):
        t = table_copy(T, name)
        lines = open(os.path.join(t, "ca_table.csv"), newline="").read().splitlines(keepends=True)
        shas = {next(csv.reader([x]))[8] for x in lines if mark in x}
        write(os.path.join(t, "ca_table.csv"), "".join(x for x in lines if mark not in x))
        m = open(os.path.join(t, "MANIFEST.csv"), newline="").read().splitlines(keepends=True)
        write(os.path.join(t, "MANIFEST.csv"), "".join(x for x in m if not any(s in x for s in shas)))
        c = open(os.path.join(t, "constructions", "CONSTRUCTIONS.csv"), newline="").read().splitlines(keepends=True)
        write(os.path.join(t, "constructions", "CONSTRUCTIONS.csv"), "".join(x for x in c if not x.startswith('"%s/' % slug)))
        shutil.rmtree(os.path.join(t, "constructions", slug))
        for n in names:
            os.remove(os.path.join(t, "arrays", n))
        return t

    def run(*a):
        return subprocess.run([PY, os.path.join(ROOT, "tools", "check_constructions.py"), sub, "--ca-verify", cav,
                               "--threads", "2", "--pr", "main", "--date", "2026-12-09"] + list(a),
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode

    ta, tb = before("ca"), before("cb")
    k = os.path.join(T, "kept-con")
    r0 = run("--table-dir", tb, "--verify-only", "--keep-out", k, "--out", os.path.join(T, "c0"))
    kept = json.load(open(os.path.join(k, "constructions.json")))["certificates"]
    check(r0 == 0 and len(kept) == 3 and all(v["outcome"] == "pass" and v["array"] for v in kept.values())
          and b"engine-products-1" not in open(os.path.join(tb, "constructions", "CONSTRUCTIONS.csv"), "rb").read(),
          "constructions --verify-only: every certificate and its stored array kept, the table untouched")
    r1 = run("--table-dir", ta, "--apply", "--out", os.path.join(T, "c1"))
    r2 = run("--table-dir", tb, "--apply", "--kept", k, "--require-kept", "--out", os.path.join(T, "c2"))
    same = all(open(os.path.join(ta, f), "rb").read() == open(os.path.join(tb, f), "rb").read()
               for f in ["ca_table.csv", "MANIFEST.csv", os.path.join("constructions", "CONSTRUCTIONS.csv")]
               + [os.path.join("arrays", n) for n in names])
    check(r1 == r2 == 0 and same, "constructions: the kept check enters the same rows, arrays and certificates")
    bad = os.path.join(T, "kept-bad")
    shutil.copytree(k, bad)
    f = sorted(os.listdir(os.path.join(bad, "arrays")))[0]
    p = os.path.join(bad, "arrays", f)
    txt = open(p).read()
    write(p, ("1" if txt[0] == "0" else "0") + txt[1:])
    tc = before("cc")
    check(run("--table-dir", tc, "--apply", "--kept", bad, "--require-kept", "--out", os.path.join(T, "c3")) == 4
          and mark.encode() not in open(os.path.join(tc, "ca_table.csv"), "rb").read(),
          "a kept array that is not the one rebuilt is not used: the submission waits")
    check(run("--table-dir", tc, "--apply", "--require-kept", "--out", os.path.join(T, "c4")) == 4,
          "constructions --require-kept without a kept check: waits (4)")
    cl = {}
    ccon.keep_fail(cl, dict(verify_only=True), "x.json", p, "the certificate is malformed: A: cannot compile tools/cphf/cphfcheck.c")
    check(cl.get("env_fault") and "kept_out" not in cl, "a failure that names the machine is not kept")
    cl = {}
    ccon.keep_fail(cl, dict(verify_only=True), "x.json", p, "the certificate is rejected by tools/construction_cert.py: [k] no")
    check(cl.get("kept_out", {}).get("outcome") == "fail", "a failure of the certificate itself is kept")


def test_workflows():
    sc = open(os.path.join(ROOT, ".github", "workflows", "submission-check.yml")).read()
    tp = open(os.path.join(ROOT, ".github", "workflows", "table-page.yml")).read()
    check("contents: read" in sc and "contents: write" not in sc, "submission-check.yml cannot write to the repository")
    check("name: check ${{ matrix.slug }}" in sc and "fail-fast: false" in sc,
          "one job per submission, named as tools/intake.py looks for it, and one failure stops no other")
    check("name: kept-${{ matrix.slug }}" in sc and "intake.py check" in sc, "the job keeps its result as kept-<slug>")
    import re
    on = sc.split("\non:", 1)[1].split("\npermissions:", 1)[0]
    check("pull_request" not in on and "push:" in on and "workflow_dispatch:" in on,
          "submission-check.yml never runs on a pull request")
    check(len(re.findall(r"python3 tools/intake.py find", tp)) == 4 and len(re.findall(r"--require-kept\"", tp)) == 2,
          "table-page.yml enters claims and constructions only with kept checks")
    check("git pull --rebase" not in tp and "pushed=no" in tp, "a moved main is not rebased onto: a new run starts")
    check(tp.count("steps.commit.outputs.pushed != 'no'") == 3, "no comment, site or next run when nothing was pushed")
    check("intake_errors.txt" in tp and tp.rstrip().endswith("exit 1"), "three failed checks turn the run red, last")


def main():
    test_find()
    test_workflows()
    with tempfile.TemporaryDirectory(prefix="caint2-") as T:
        cav = os.path.join(T, "ca_verify")
        subprocess.run(["cc", "-O3", "-pthread", "-o", cav, os.path.join(ROOT, "ca_verify.c")], check=True)
        test_claims(T, cav)
        test_constructions(T, cav)
    print("%d passed, %d failed" % (RESULT[True], RESULT[False]))
    return 1 if RESULT[False] else 0


if __name__ == "__main__":
    sys.exit(main())
