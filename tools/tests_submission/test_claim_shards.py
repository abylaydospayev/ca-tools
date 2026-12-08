#!/usr/bin/env python3
"""Arrays of claims.csv whose full check does not fit the table workflow's budget per array (since
2026-12-07): on a pull request a screen that runs out of time leaves the claim "deferred" (checked
exactly after the merge), not failed, while a screen that finds a gap still fails it; on main the claim is
planned by check_upgrades.py (kind "claims", the array read from the submission folder), checked in
shards, combined, and entered by check_submission.py --apply --exact-result. Without a result the
submission waits (exit 4, nothing entered); a result whose outcome does not match its shard outputs is
refused; an array shown not to be covering by its shards fails (exit 1)."""
import csv, json, os, random, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import check_submission as cs
import external_array as ea
import builds_on as bo

TINY = "0.0000001"


def oa(rng, n=1):
    """an OA(9; 2, 4, 3), its rows shuffled, n copies (a covering array at strength 2)"""
    rows = [[a, b, (a + b) % 3, (a + 2 * b) % 3] for a in range(3) for b in range(3)] * n
    rng.shuffle(rows)
    return rows


def wide(rng, k=40, n=100):
    """a random covering array of strength 2, 3 symbols and k columns, wide enough (k past the screen
    window) that the pull-request check screens it rather than checking it in full"""
    while True:
        rows = [[rng.randrange(3) for _ in range(k)] for _ in range(n)]
        if all(len({(r[i], r[j]) for r in rows}) == 9 for i in range(k) for j in range(i + 1, k)):
            return rows


def make_sub(root, slug, arrays, t=2, k=4):
    sub = os.path.join(root, "submissions", slug)
    os.makedirs(sub)
    with open(os.path.join(sub, "claims.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cs.CLAIMS_HEADER)
        for name, rows in arrays:
            with open(os.path.join(sub, name), "w") as g:
                g.write("".join(" ".join(map(str, r)) + "\n" for r in rows))
            w.writerow([str(t), "3", str(k), str(len(rows)), name, "test", "test array", "oa-bush1952", "Test Person", ""])
    with open(os.path.join(sub, "HOW.md"), "w") as f:
        f.write("Construction: test\n\nBuilt from: nothing\n\nProgram: none\n\nAI tools used: no\n")
    return sub


def run(args):
    p = subprocess.run([sys.executable] + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True)
    return p.returncode, p.stdout


def shards(sub, td, out, plan_path, nshards, budget=TINY):
    up = os.path.join(TOOLS, "check_upgrades.py")
    rc, txt = run([up, sub, "--plan", plan_path, "--table-budget-minutes", budget, "--table-threads", "1",
                   "--table-dir", td])
    assert rc == 0, txt
    doc = json.load(open(plan_path))
    for e in doc["entries"]:
        e["shards"] = nshards
    doc["tasks"] = ["u%d-s%d" % (e["index"], j) for e in doc["entries"] for j in range(nshards)]
    json.dump(doc, open(plan_path, "w"))
    for task in doc["tasks"]:
        rc, txt = run([up, sub, "--run", plan_path, "--task", task, "--out", os.path.join(out, "tasks"),
                       "--threads", "1", "--table-dir", td])
        assert rc == 0, txt
    rc, txt = run([up, sub, "--results", plan_path, "--tasks", os.path.join(out, "tasks"),
                   "--out", os.path.join(out, "res")])
    return rc, txt, doc


def check_sub(sub, td, exe, out, apply=False, res=None, budget=TINY):
    args = [os.path.join(TOOLS, "check_submission.py"), sub, "--table-dir", td, "--ca-verify", exe,
            "--threads", "1", "--budget-minutes", budget, "--out", out, "--credit-offline"]
    if apply:
        args.append("--apply")
    if res:
        args += ["--exact-result", res]
    rc, txt = run(args)
    rep = open(os.path.join(out, "report.md"), encoding="utf-8").read() if os.path.exists(
        os.path.join(out, "report.md")) else txt
    return rc, rep


def rows_from(td, slug):
    return [r for r in csv.DictReader(open(os.path.join(td, "ca_table.csv"), encoding="utf-8"))
            if "submission %s" % slug in r["notes"]]


def make_table(td):
    os.makedirs(os.path.join(td, "arrays"))
    for fn, hdr, rows in (("ca_table.csv", cs.TABLE_HEADER, []), ("MANIFEST.csv", cs.MANIFEST_HEADER, []),
                          ("references.csv", bo.HEADER,
                           [["oa-bush1952", r"\bbush\b", "K. A. Bush, Orthogonal arrays of index unity, "
                             "Ann. Math. Statist. 23 (1952) 426-434", ""]])):
        with open(os.path.join(td, fn), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n"); w.writerow(hdr); w.writerows(rows)


def main():
    fails = 0

    def check(name, ok, detail=""):
        nonlocal fails
        print("%s: %s" % (name, "PASS" if ok else "FAIL " + detail[-1500:]))
        fails += not ok
    rng = random.Random(7)
    with tempfile.TemporaryDirectory() as d:
        td = os.path.join(d, "table"); make_table(td)
        exe = os.path.join(d, "ca_verify")
        subprocess.run(["cc", "-O3", "-pthread", "-o", exe, os.path.join(REPO, "ca_verify.c")], check=True)
        check("the rule of check_submission is the one of deposits",
              cs.sharded_after_merge(9, 2, 3, 4, 2, 1e-4) == ea.deferred(9, 2, 3, 4, 2, 1e-4))

        subw = make_sub(d, "test-claims-wide", [("CA_100_2_40_3.txt", wide(rng))], k=40)
        rc, rep = check_sub(subw, td, exe, os.path.join(d, "pr"))
        check("pull request, screen out of time: deferred, not failed", rc == 0 and "| deferred |" in rep
              and "Checked exactly after the merge" in rep, rep)

        # an array too narrow to screen (k at most the screen window) whose full check runs out of time:
        # deferred too, not failed (in process, with ca_verify answering "timeout")
        subn = make_sub(d, "test-claims-narrow", [("CA_9_2_4_3.txt", oa(rng))])
        real = cs.run_ca_verify
        cs.run_ca_verify = lambda *a, **kw: dict(outcome="timeout", seconds=1.0, missing=[], stderr="",
                                                 summary="timeout")
        try:
            outn = os.path.join(d, "pr-narrow")
            rc = cs.main([subn, "--table-dir", td, "--ca-verify", exe, "--threads", "1",
                          "--budget-minutes", TINY, "--out", outn, "--credit-offline"])
        finally:
            cs.run_ca_verify = real
        rep = open(os.path.join(outn, "report.md"), encoding="utf-8").read()
        check("pull request, too narrow to screen and out of time: deferred, not failed",
              rc == 0 and "| deferred |" in rep and "too narrow to screen; after the merge" in rep, rep)

        sub = make_sub(d, "test-claims-good", [("CA_9_2_4_3.txt", oa(rng)), ("CA_18_2_4_3.txt", oa(rng, 2))])
        rc, rep = check_sub(sub, td, exe, os.path.join(d, "pr-fast"))
        check("pull request, a small array the model calls slow but that finishes: verified there",
              rc == 0 and "verified exhaustively" in rep and "| deferred |" not in rep, rep)

        rc, rep = check_sub(sub, td, exe, os.path.join(d, "wait"), apply=True)
        check("main, no result yet: waiting, exit 4, nothing entered",
              rc == 4 and "Not applied yet" in rep and not rows_from(td, "test-claims-good"), rep)

        out = os.path.join(d, "good")
        rc, txt, doc = shards(sub, td, out, os.path.join(d, "good.json"), 3)
        check("plan of kind claims, both claims, read from the submission folder, 3 shards each",
              doc["kind"] == "claims" and [e["index"] for e in doc["entries"]] == [0, 1]
              and all(e["source"]["path"].startswith("submissions/test-claims-good/") for e in doc["entries"])
              and len(doc["tasks"]) == 6, json.dumps(doc)[:600])
        check("shards combined: both claims verified", rc == 0 and txt.count("(VERIFIED)") == 2, txt)

        bad = os.path.join(d, "tampered")
        shutil.copytree(os.path.join(out, "res"), bad)
        r = json.load(open(os.path.join(bad, "result.json")))
        r["entries"][0]["outcome"] = "incomplete"
        json.dump(r, open(os.path.join(bad, "result.json"), "w"))
        rc, rep = check_sub(sub, td, exe, os.path.join(d, "tampered-out"), apply=True, res=bad)
        check("result that disagrees with its shard outputs: refused",
              rc not in (0, 4) and "the result says incomplete" in rep and not rows_from(td, "test-claims-good"), rep)

        rc, rep = check_sub(sub, td, exe, os.path.join(d, "enter"), apply=True, res=os.path.join(out, "res"))
        got = rows_from(td, "test-claims-good")
        check("main with the result: exit 0, two VERIFIED rows", rc == 0 and len(got) == 2
              and all(x["tier"] == "VERIFIED" for x in got) and "sharded exact check on main" in rep, rep)

        broken = oa(rng); broken[0] = list(broken[1])
        sub2 = make_sub(d, "test-claims-broken", [("CA_9_2_4_3.txt", broken)])
        rc, rep = check_sub(sub2, td, exe, os.path.join(d, "pr2"), budget="1")
        check("pull request, an array with a gap: still fails", rc == 1 and "NOT A COVERING ARRAY" in rep, rep)
        out2 = os.path.join(d, "broken")
        rc, txt, _ = shards(sub2, td, out2, os.path.join(d, "broken.json"), 2)
        check("an array with a gap: the shard check fails it", rc == 1 and "NOT A COVERING ARRAY" in txt, txt)
        rc, rep = check_sub(sub2, td, exe, os.path.join(d, "enter2"), apply=True, res=os.path.join(out2, "res"))
        check("an array with a gap: not entered, exit 1",
              rc == 1 and "NOT A COVERING ARRAY" in rep and not rows_from(td, "test-claims-broken"), rep)
        # a submission whose arrays together need more than the checking time of one submission
        # (BATCH_MINUTES, lowered here): the claims past it are deferred on the pull request, planned for
        # shards like a slow array, and wait on main; the first claim is checked as usual
        import check_upgrades as cu
        subb = make_sub(d, "test-claims-batch", [("CA_9_2_4_3.txt", oa(rng)), ("CA_18_2_4_3.txt", oa(rng, 2)),
                                                 ("CA_27_2_4_3.txt", oa(rng, 3))])
        old_bm = cs.BATCH_MINUTES
        cs.BATCH_MINUTES = 1e-9
        try:
            outb = os.path.join(d, "pr-batch")
            rc = cs.main([subb, "--table-dir", td, "--ca-verify", exe, "--threads", "1", "--budget-minutes", "1",
                          "--out", outb, "--credit-offline"])
            rep = open(os.path.join(outb, "report.md"), encoding="utf-8").read()
            check("batch over the time of one submission: passes, claims 2 and 3 deferred",
                  rc == 0 and rep.count("| deferred |") == 2 and "together need more than" in rep
                  and "verified exhaustively" in rep, rep)
            pb = os.path.join(d, "batch.json")
            rc = cu.main([subb, "--plan", pb, "--table-budget-minutes", "1", "--table-threads", "1",
                          "--table-dir", td])
            doc = json.load(open(pb))
            check("the planner takes the same claims (2 and 3)",
                  rc == 0 and doc["kind"] == "claims" and [e["index"] for e in doc["entries"]] == [1, 2],
                  json.dumps(doc)[:600])
            outw = os.path.join(d, "main-batch")
            rc = cs.main([subb, "--table-dir", td, "--ca-verify", exe, "--threads", "1", "--budget-minutes", "1",
                          "--out", outw, "--credit-offline", "--apply"])
            check("on main without the shard result: waits (exit 4), nothing entered",
                  rc == 4 and not rows_from(td, "test-claims-batch"),
                  open(os.path.join(outw, "report.md"), encoding="utf-8").read())
        finally:
            cs.BATCH_MINUTES = old_bm
        # a folder that also holds certificates (as vandergalien-tabu-reductions-2026-12): the pull request check
        # reads both files, but the certificates' own step enters them on main, so they cannot stop the claims there
        subm = make_sub(d, "test-claims-mixed", [("CA_mixed.txt", oa(rng, 3))])
        with open(os.path.join(subm, "certificates.csv"), "w") as f:
            f.write("not a certificate list\n")
        for apply, want in ((False, 1), (True, 0)):
            rc, rep = check_sub(subm, td, exe, os.path.join(d, "mixed-%d" % apply), apply=apply, budget="1")
            check("claims and certificates in one folder, %s: exit %d" % ("on main" if apply else "pull request", want),
                  rc == want and bool(rows_from(td, "test-claims-mixed")) == apply, rep)
        pm = os.path.join(d, "mixed.json")
        rc, txt = run([os.path.join(TOOLS, "check_upgrades.py"), subm, "--plan", pm, "--part", "claims",
                       "--table-budget-minutes", TINY, "--table-threads", "1", "--table-dir", td])
        check("its claims are planned for the sharded check", rc == 0 and json.load(open(pm))["kind"] == "claims"
              and len(json.load(open(pm))["entries"]) == 1, txt)
    print("claim shards: %s" % ("all passed" if not fails else "%d failed" % fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
