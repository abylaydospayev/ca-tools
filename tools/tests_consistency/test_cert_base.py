#!/usr/bin/env python3
"""consistency.py rebuilds a construction certificate when one of its inputs changed since --base, and only then.

A repository of its own with three small certificates (no copy of the live table). Each case changes one input and
counts the certificates that check_constructions hands to construction_cert.run.

  - nothing changed: none is rebuilt
  - no --base, or a base that cannot be read: all are rebuilt
  - a new line of CONSTRUCTIONS.csv, a changed file in a certificate's folder, a stored array that a certificate
    names added to or removed from MANIFEST.csv: the certificates it touches, and no others
  - a certificate whose ingredients the frame rebuilds (roux-1): always
  - a certificate edited without its line: its sha256 no longer matches, and that is a problem
  - cert_code_changed: a revision of another repository is not a change of the code (the fault of 2026-11-29 to
    2026-12-08, when the tests repeated hours of proofs at every call); a real change is

Usage: test_cert_base.py. Standard library only, under 5 seconds.
"""
import csv
import hashlib
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import consistency as C  # noqa: E402
import construction_cert  # noqa: E402

PASS, FAIL = [], []


def check(ok, name):
    (PASS if ok else FAIL).append(name)
    print("%s %s" % ("PASS" if ok else "FAIL", name), flush=True)


def git(*a):
    return subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@x"] + list(a), check=True,
                          stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()


ING = "a" * 64                       # a stored array that the certificate two/y.json names
ARR = {"one/x.json": "1" * 64, "two/y.json": "2" * 64, "three/z.json": "3" * 64}
KIND = {"one/x.json": "fuse-1", "two/y.json": "derive-1", "three/z.json": "roux-1"}


def listing(extra=()):
    out = []
    for f in list(ARR) + list(extra):
        path = os.path.join(C.CONS, *f.split("/"))
        out.append([f, 2, 3, 4, 9, KIND.get(f, "fuse-1"), hashlib.sha256(open(path, "rb").read()).hexdigest(),
                    ARR.get(f, "4" * 64), "construction_cert test", ""])
    with open(C.CONS_LIST, "w", newline="") as fo:
        w = csv.writer(fo, lineterminator="\n")
        w.writerow(C.CONS_HEADER)
        w.writerows(out)


def manifest(shas):
    with open(C.MANIFEST, "w") as f:
        f.write("file,sha256\n" + "".join("CA_%d.txt,%s\n" % (i, s) for i, s in enumerate(shas)))


def rebuilt(since_base, full=False, part=None):
    """the certificates check_constructions rebuilds, and the problems it reports"""
    lst = list(csv.DictReader(open(C.CONS_LIST, newline="")))
    rows = [dict(t=c["t"], v=c["v"], k=c["k"], N=c["N"], tier="VERIFIED", array_sha256=c["array_sha256"],
                 verify_stamp="construction_cert test", family_sha256="") for c in lst]
    man = list(csv.DictReader(open(C.MANIFEST, newline="")))
    by = {os.path.join(C.CONS, *c["file"].split("/")): c for c in lst}
    ran = []

    def run(path, *a, **kw):
        ran.append(os.path.relpath(path, C.CONS))
        c = by[path]
        return dict(ok=True, sha256=c["array_sha256"], construction=c["construction"], failures=[])
    real, construction_cert.run = construction_cert.run, run
    del C.problems[:]
    try:
        C.check_constructions(rows, man, full=full, since=C.CertBase(since_base, man) if since_base else None, part=part)
    finally:
        construction_cert.run = real
    return sorted(ran), list(C.problems)


def main():
    start = os.getcwd()
    with tempfile.TemporaryDirectory(prefix="cacertbase-") as T:
        os.chdir(T)
        for f in ARR:
            path = os.path.join(C.CONS, *f.split("/"))
            os.makedirs(os.path.dirname(path))
            open(path, "w").write('{"ingredient": "%s"}' % (ING if f == "two/y.json" else "none"))
        open(os.path.join(C.CONS, "one", "extra.txt"), "w").write("read by x.json\n")
        manifest([ING])
        listing()
        git("init", "-q")
        git("add", "-A")
        git("commit", "-qm", "base")
        base = git("rev-parse", "HEAD")

        check(rebuilt(base) == (["three/z.json"], []), "nothing changed: only the roux-1 certificate is rebuilt")
        check(rebuilt(None)[0] == sorted(ARR), "no base: every certificate is rebuilt")
        check(sorted(sum((rebuilt(None, True, (i, 2))[0] for i in range(2)), [])) == sorted(ARR),
              "the parts of the nightly job hold every certificate once")
        check(rebuilt("0" * 40)[0] == sorted(ARR), "a base that cannot be read: every certificate is rebuilt")

        os.makedirs(os.path.join(C.CONS, "four"))
        open(os.path.join(C.CONS, "four", "n.json"), "w").write("{}")
        listing(["four/n.json"])
        check(rebuilt(base) == (["four/n.json", "three/z.json"], []), "a new certificate is rebuilt, the old ones are not")
        listing()

        open(os.path.join(C.CONS, "one", "extra.txt"), "w").write("changed\n")
        check(rebuilt(base)[0] == ["one/x.json", "three/z.json"], "a changed file in its folder: rebuilt")
        git("checkout", "-q", "--", C.CONS)

        manifest([])
        check(rebuilt(base)[0] == ["three/z.json", "two/y.json"], "its stored ingredient removed: rebuilt")
        manifest([ING, "b" * 64])
        check(rebuilt(base)[0] == ["three/z.json"], "an array it does not name added: not rebuilt")
        manifest([ING])

        open(os.path.join(C.CONS, "one", "x.json"), "w").write('{"ingredient": "other"}')
        _, probs = rebuilt(base)
        check(any("one/x.json" in p and "sha256" in p for p in probs), "a tampered certificate is a problem")
        git("checkout", "-q", "--", C.CONS)

        check(not C.cert_code_changed(base), "a revision of the table's own repository is not a change of the code")
        os.chdir(ROOT)
        check(not C.cert_code_changed("HEAD") or bool(git("status", "--porcelain", "--", *C.CERT_CODE)),
              "the code at HEAD is not changed")
        check(C.cert_code_changed("0" * 40), "in the code's own repository an unreadable base counts as a change")
        os.chdir(start)
    print("\n%d passed, %d failed" % (len(PASS), len(FAIL)))
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
