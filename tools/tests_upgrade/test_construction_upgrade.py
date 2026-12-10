#!/usr/bin/env python3
"""Upgrade requests of kind construction (tools/check_upgrades.py, since 2026-12-09), and cyclo-1 with
constant_rows_first (tools/construction_cert.py).

On a copy of the table where the VERIFIED row of CA(359; 5, 359, 2) (smolen-2026-11-cyclo-1, a cyclo-1 certificate)
is turned back into a SCREENED row without its listing:
  - --light: the certificate is rebuilt without its coverage proof and found to give the row's array; a certificate
    of another array, a missing certificate, two certificates for one array, a certificate of other parameters and a
    malformed one are refused
  - --plan, --run, --results, --apply-result --apply: one job, every check passed, the row entered as VERIFIED with a
    construction_cert stamp, the certificate copied under table/constructions/<slug>/ and listed, MANIFEST screened ->
    the comparison; the rows and listing agree with tools/consistency.py check_constructions
  - decide: a failed check, an environment fault, another array, a skipped check, a job that did not finish
  - the plan of a cyclo-1 certificate is estimated, within the shard time for Ulrike Groemping's CA(5318; 5, 2659, 3)
  - cyclo-1 constant_rows_first: the constant rows before the others, the same rows otherwise; refused without
    constant_rows or with a value that is not true or false

Usage: test_construction_upgrade.py. Standard library only; under a minute.
"""
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import check_upgrades as cu  # noqa: E402
import construction_cert as ccert  # noqa: E402

RESULT = {True: 0, False: 0}
PY = sys.executable
SLUG0 = "smolen-2026-11-cyclo-1"
CERT0 = "CA_359_5_359_2.cert.json"
SHA0 = "6b970384a6a18958a5f65a3a431641b50923dc62a6732610b00a94d9c0b620ee"


def check(ok, name):
    RESULT[bool(ok)] += 1
    print("%s %s" % ("PASS" if ok else "FAIL", name), flush=True)


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def screened_repo(T):
    """a repository-shaped copy where the VERIFIED row of SHA0 is SCREENED and its listing is gone"""
    r = os.path.join(T, "repo")
    os.makedirs(r)
    os.symlink(os.path.join(ROOT, "tools"), os.path.join(r, "tools"))
    shutil.copyfile(os.path.join(ROOT, "ca_verify.c"), os.path.join(r, "ca_verify.c"))
    subprocess.run(["cp", "-al", os.path.join(ROOT, "table"), os.path.join(r, "table")], check=True)
    t = os.path.join(r, "table")
    for f in ("ca_table.csv", "MANIFEST.csv", os.path.join("constructions", "CONSTRUCTIONS.csv")):
        os.remove(os.path.join(t, f))
        shutil.copyfile(os.path.join(ROOT, "table", f), os.path.join(t, f))
    rows = list(csv.reader(open(os.path.join(t, "ca_table.csv"), newline="", encoding="utf-8")))
    hdr = rows[0]
    col = {name: hdr.index(name) for name in ("tier", "array_sha256", "verify_stamp", "notes")}
    out = [hdr]
    for rec in rows[1:]:
        cell = dict(zip(hdr, rec))
        if cell.get("array_sha256") == SHA0 and cell.get("tier") == "VERIFIED":
            rec[col["tier"]] = "SCREENED"
            rec[col["verify_stamp"]] = "ca_verify 0000000 2026-11-18 test (screened: 20 random windows of 30 columns)"
            rec[col["notes"]] = "credit: Christopher Smolen; SCREENED, not exhaustively verified (test fixture)"
        out.append(rec)
    with open(os.path.join(t, "ca_table.csv"), "w", newline="", encoding="utf-8") as f:
        csv.writer(f, lineterminator="\n").writerows(out)
    m = open(os.path.join(t, "MANIFEST.csv"), encoding="utf-8").read().split("\n")
    m = [l.replace('"equals_best","%s"' % SHA0, '"screened","%s"' % SHA0).replace(',1,"equals_best"', ',1,"screened"')
         if l.startswith('"CA_359_5_359_2.txt"') else l for l in m]
    write(os.path.join(t, "MANIFEST.csv"), "\n".join(m))
    lst = open(os.path.join(t, "constructions", "CONSTRUCTIONS.csv"), encoding="utf-8").read().split("\n")
    write(os.path.join(t, "constructions", "CONSTRUCTIONS.csv"),
          "\n".join(l for l in lst if not l.startswith('"%s/%s"' % (SLUG0, CERT0))))
    cdir = os.path.join(t, "constructions", SLUG0)
    keep = [n for n in os.listdir(cdir) if n != CERT0]
    shutil.rmtree(cdir)
    os.makedirs(cdir)
    for n in keep:
        shutil.copyfile(os.path.join(ROOT, "table", "constructions", SLUG0, n), os.path.join(cdir, n))
    return r, hdr


def request(r, slug, certs, sha=SHA0, kind="construction"):
    d = os.path.join(r, "submissions", slug)
    os.makedirs(d)
    write(os.path.join(d, "upgrade.csv"), "kind,sha256,credit,notes\n%s,%s,Ulrike Groemping,a test\n" % (kind, sha))
    for name, doc in certs:
        write(os.path.join(d, name), doc if isinstance(doc, str) else json.dumps(doc, indent=1) + "\n")
    return d


def cu_main(*a):
    try:
        return cu.main(list(a))
    except SystemExit as e:
        return e.code


def quiet(f, *a):
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        return f(*a)


def test_cyclo_order():
    base = {"format": "construction-cert-1", "construction": "cyclo-1", "t": 3, "v": 3, "p": 31, "g": 3, "form": "plain",
            "shifts": [0, 1], "constant_rows": [0, 2], "expected": {"N": 64, "k": 31, "array_sha256": "0" * 64}}
    last = ccert.load_cyclo(dict(base), b"x", None, None)
    first = ccert.load_cyclo(dict(base, constant_rows_first=True), b"x", None, None)
    a, b = list(ccert.cyclo_rows(last)), list(ccert.cyclo_rows(first))
    check(b[:2] == [[0] * 31, [2] * 31] and b[2:] == a[:-2] and a[-2:] == b[:2],
          "cyclo-1 constant_rows_first: the constant rows first, the other rows the same and in the same order")
    for bad, what in ((dict(base, constant_rows=[], constant_rows_first=True), "without constant rows"),
                      (dict(base, constant_rows_first="yes"), "a value that is not true or false")):
        try:
            ccert.load_cyclo(bad, b"x", None, None)
            check(False, "constant_rows_first refused " + what)
        except ccert.CertError:
            check(True, "constant_rows_first refused " + what)


def test_plan_estimate():
    a = argparse.Namespace(runner_threads=4, shard_hours=5.0)
    c = ccert.load_cyclo({"format": "construction-cert-1", "construction": "cyclo-1", "t": 5, "v": 3, "p": 2659, "g": 2,
                          "form": "plain", "shifts": [0, 1],
                          "expected": {"N": 5318, "k": 2659, "array_sha256": "0" * 64}}, b"x", None, None)
    p, est = cu.construction_plan(dict(cert_params=c, construction_kind="cyclo-1", N=5318), a)
    check(p["exact"] and p["shards"] == 1 and 1.0 < p["shard_hours"] < 5.0,
          "cyclo-1 CA(5318; 5, 2659, 3): one job, estimated within the shard time (%.2f h)" % (p["shard_hours"] or -1))


def test_decide():
    p = dict(kind="construction", sha256=SHA0, exact=True, shards=1, file_sha256="f" * 64)
    head = "# task: u0-s0\n# kind: construction\n# certificate: x.cert.json\n# certificate_sha256: %s\n" % ("f" * 64)
    good = head + "# array_sha256: %s\n# construction: cyclo-1\n# passed: a,b\n# skipped: \n# exit: 0\n" % SHA0
    check(cu.decide(p, [good])[0] == "verified", "decide: every check passed and the row's array: verified")
    check(cu.decide(p, [good.replace("# exit: 0", "# failure: [cyclo_coverage] columns 0 and 1: missing\n# exit: 1")])[0] == "failed",
          "decide: a check of the certificate failed: failed")
    check(cu.decide(p, [good.replace("# exit: 0", "# failure: [x] cannot compile tools/a.c\n# exit: 1")])[0] == "incomplete",
          "decide: a fault of the machine: incomplete, the row stays SCREENED")
    check(cu.decide(p, [good.replace(SHA0, "a" * 64)])[0] == "failed", "decide: the certificate rebuilds another array: failed")
    check(cu.decide(p, [good.replace("# skipped: ", "# skipped: cyclo_coverage")])[0] == "incomplete",
          "decide: a check skipped: incomplete")
    check(cu.decide(p, [good.replace("# exit: 0\n", "")])[0] == "incomplete", "decide: the job did not finish: incomplete")
    check(cu.decide(p, [good.replace("f" * 64, "e" * 64)])[0] == "incomplete", "decide: another certificate file: incomplete")
    check(cu.decide(p, [])[0] == "incomplete", "decide: no output: incomplete")


def test_request(T):
    r, _ = screened_repo(T)
    t = os.path.join(r, "table")
    cert = json.load(open(os.path.join(ROOT, "table", "constructions", SLUG0, CERT0)))
    base = ["--table-dir", t, "--date", "2026-12-09"]

    def light(slug, certs, **kw):
        d = request(r, slug, certs, **kw)
        rc = quiet(cu_main, d, "--light", "--out", os.path.join(T, "l-" + slug), *base)
        rep = open(os.path.join(T, "l-" + slug, "report.md")).read()
        return rc, rep

    rc, rep = light("up-good", [(CERT0, cert)])
    check(rc == 0 and "the certificate rebuilds the row's array" in rep and "cyclo_coverage runs after the merge" in rep,
          "--light: the certificate rebuilt without its coverage proof gives the row's array")
    other = dict(cert, g=cert["g"], p=cert["p"])
    other["expected"] = dict(cert["expected"])
    other["diag"] = 1
    rc, rep = light("up-other", [(CERT0, other)])
    check(rc == 1 and ("the rebuilt array has canonical sha256" in rep or "rebuilds the array" in rep),
          "--light: a certificate of another array is refused")
    rc, rep = light("up-none", [])
    check(rc == 1 and "no *.cert.json" in rep, "--light: no certificate: refused")
    rc, rep = light("up-two", [(CERT0, cert), ("b.cert.json", cert)])
    check(rc == 1 and "2 certificates" in rep, "--light: two certificates for one array: refused")
    wrong = dict(cert, expected=dict(cert["expected"], N=360))
    rc, rep = light("up-params", [(CERT0, wrong)])
    check(rc == 1 and "expects CA(360" in rep, "--light: a certificate of other parameters: refused")
    rc, rep = light("up-bad", [(CERT0, "{not json")])
    check(rc == 1 and "not valid JSON" in rep, "--light: a malformed certificate: refused")
    rc, rep = light("up-dup", [(CERT0, cert)], sha=SHA0)
    with open(os.path.join(r, "submissions", "up-dup", "upgrade.csv"), "a") as f:
        f.write("array,%s,Ulrike Groemping,again\n" % SHA0)
    rc = quiet(cu_main, os.path.join(r, "submissions", "up-dup"), "--light", "--out", os.path.join(T, "l-dup2"), *base)
    check(rc == 1 and "named twice" in open(os.path.join(T, "l-dup2", "report.md")).read(),
          "--light: one sha named as construction and as array: refused")

    # the whole route, on main
    sub = os.path.join(r, "submissions", "up-good")
    plan = os.path.join(T, "plan.json")
    rc1 = quiet(cu_main, sub, "--plan", plan, *base)
    doc = json.load(open(plan))
    check(rc1 == 0 and doc["tasks"] == ["u0-s0"] and doc["entries"][0]["method"] == "construction_cert"
          and doc["entries"][0]["cert"] == CERT0, "--plan: one job running the certificate")
    rc2 = quiet(cu_main, sub, "--run", plan, "--task", "u0-s0", "--out", os.path.join(T, "tasks"), "--threads", "2", *base)
    out = open(os.path.join(T, "tasks", "u0-s0.txt")).read()
    check(rc2 == 0 and "# array_sha256: %s" % SHA0 in out and "cyclo_coverage" in out and "# exit: 0" in out,
          "--run: every check of the certificate, the coverage proof included, passed")
    rc3 = quiet(cu_main, sub, "--results", plan, "--tasks", os.path.join(T, "tasks"), "--out", os.path.join(T, "res"), *base)
    res = json.load(open(os.path.join(T, "res", "result.json")))
    check(rc3 == 0 and res["entries"][0]["outcome"] == "verified", "--results: verified")
    before = open(os.path.join(t, "ca_table.csv"), encoding="utf-8").read()
    rc4 = quiet(cu_main, sub, "--apply-result", os.path.join(T, "res"), "--apply", "--out", os.path.join(T, "app"), *base)
    after = open(os.path.join(t, "ca_table.csv"), encoding="utf-8").read()
    new = list(csv.DictReader(after[len(before):].splitlines(), fieldnames=list(csv.reader([before.split("\n")[0]]))[0]))
    check(rc4 == 0 and len(new) == 1 and new[0]["tier"] == "VERIFIED" and new[0]["array_sha256"] == SHA0
          and new[0]["verify_stamp"].startswith("construction_cert ") and "(cyclo-1, exact)" in new[0]["verify_stamp"]
          and new[0]["notes"].startswith("credit: Christopher Smolen; exact check of the SCREENED row")
          and "requested in submissions/up-good by Ulrike Groemping" in new[0]["notes"],
          "--apply-result --apply: one VERIFIED row, stamp construction_cert, the SCREENED row's credit kept")
    lst = list(csv.DictReader(open(os.path.join(t, "constructions", "CONSTRUCTIONS.csv"), encoding="utf-8")))
    mine = [x for x in lst if x["file"] == "up-good/%s" % CERT0]
    check(len(mine) == 1 and mine[0]["array_sha256"] == SHA0 and mine[0]["stored"] == "CA_359_5_359_2.txt"
          and mine[0]["check"].startswith(new[0]["verify_stamp"].split(" (")[0])
          and os.path.isfile(os.path.join(t, "constructions", "up-good", CERT0)),
          "the certificate copied under table/constructions/up-good/ and listed, check and stored as the route writes them")
    man = [m for m in csv.DictReader(open(os.path.join(t, "MANIFEST.csv"), encoding="utf-8")) if m["sha256"] == SHA0]
    check(len(man) == 1 and man[0]["status"] == "equals_best" and man[0]["status_at_entry"] == "equals_best"
          and man[0]["verify_stamp"] == new[0]["verify_stamp"], "MANIFEST: screened -> equals_best, the new stamp")
    # tools/consistency.py check_constructions on the result (it reads table/ from the working directory)
    code = ("import sys, os; sys.path.insert(0, 'tools'); import consistency as c, csv; "
            "rows = list(csv.DictReader(open(c.TABLE, newline='', encoding='utf-8'))); "
            "man = list(csv.DictReader(open(c.MANIFEST, newline='', encoding='utf-8'))); "
            "n = c.check_constructions(rows, man, part=()); "
            "[print('PROBLEM', x) for x in c.problems]; print('LISTINGS', n)")
    p = subprocess.run([PY, "-c", code], cwd=r, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    probs = [l for l in p.stdout.splitlines() if l.startswith("PROBLEM") and ("up-good" in l or "359,359" in l or SHA0[:12] in l)]
    check(p.returncode == 0 and "LISTINGS" in p.stdout and not probs,
          "tools/consistency.py check_constructions accepts the new row and listing%s"
          % ("" if not probs else ": " + probs[0][:200]))
    rc5 = quiet(cu_main, sub, "--apply-result", os.path.join(T, "res"), "--apply", "--out", os.path.join(T, "app2"), *base)
    check(rc5 == 1 and "already has a VERIFIED row" in open(os.path.join(T, "app2", "report.md")).read(),
          "applied twice: refused, the row already has a VERIFIED row")


def main():
    test_cyclo_order()
    test_plan_estimate()
    test_decide()
    with tempfile.TemporaryDirectory(prefix="cacu-") as T:
        test_request(T)
    print("%d passed, %d failed" % (RESULT[True], RESULT[False]))
    return 1 if RESULT[False] else 0


if __name__ == "__main__":
    sys.exit(main())
