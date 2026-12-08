#!/usr/bin/env python3
"""A submitted array above 1 MiB is read from its submission folder, not stored a second time.

A small table of its own, with the 1 MiB line lowered (CA_GZIP_ABOVE) so that small orthogonal arrays are on both
sides of it. With check_submission.py --apply --raw-base URL:

  - the array above the line gets its table row and a line of EXTERNAL.csv naming its file at that commit, and no
    file in table/arrays; the small one is stored as before
  - the file the location names, read as tools/external_array.py reads a deposit, hashes to the row
  - a file the check had to adjust (symbols 1 to v with a header line) is stored in table/arrays as before
  - consistency.py accepts the table's EXTERNAL.csv, and the array cannot be entered twice
  - without --raw-base everything is stored, as before

and consistency.check_sizes counts a stored file only if its bytes are not those of a file under submissions/.

Usage: test_large_arrays.py. Standard library and cc, under 30 seconds.
"""
import csv
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS)
import check_submission as cs  # noqa: E402
import consistency as C  # noqa: E402
import external_array as ea  # noqa: E402
import builds_on as bo  # noqa: E402

URL = "https://github.com/owner/repo/raw/" + "ab" * 20
RESULT = {True: 0, False: 0}


def check(ok, name, detail=""):
    RESULT[bool(ok)] += 1
    print("%s %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "\n" + detail[-1500:]), flush=True)


def oa(q, k):
    """OA(q^2; 2, k, q), q prime"""
    return [[(a + m * b) % q for m in range(k - 1)] + [b] for a in range(q) for b in range(q)]


def make_table(td):
    os.makedirs(os.path.join(td, "arrays"))
    for fn, hdr, rows in (("ca_table.csv", cs.TABLE_HEADER, []), ("MANIFEST.csv", cs.MANIFEST_HEADER, []),
                          ("constant_rows.csv", C.CONSTANT_ROWS_HEADER, []),
                          ("references.csv", bo.HEADER,
                           [["oa-bush1952", r"\bbush\b", "K. A. Bush, Orthogonal arrays of index unity, "
                             "Ann. Math. Statist. 23 (1952) 426-434", ""]])):
        with open(os.path.join(td, fn), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(hdr)
            w.writerows(rows)


def submission(root, slug, arrays):
    sub = os.path.join(root, "submissions", slug)
    os.makedirs(sub)
    with open(os.path.join(sub, "claims.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cs.CLAIMS_HEADER)
        for name, rows, v, text in arrays:
            open(os.path.join(sub, name), "w").write(text)
            w.writerow([2, v, len(rows[0]), len(rows), name, "test", "test array", "oa-bush1952", "Test Person", ""])
    open(os.path.join(sub, "HOW.md"), "w").write(
        "Construction: test\n\nBuilt from: nothing\n\nProgram: none\n\nAI tools used: no\n")
    return sub


def apply(sub, td, exe, out, *extra):
    p = subprocess.run([sys.executable, os.path.join(TOOLS, "check_submission.py"), sub, "--table-dir", td,
                        "--ca-verify", exe, "--threads", "1", "--out", out, "--credit-offline", "--apply"] + list(extra),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                       env=dict(os.environ, CA_GZIP_ABOVE="300"))
    return p.returncode, p.stdout


def records(td, name):
    p = os.path.join(td, name)
    return list(csv.DictReader(open(p, newline="", encoding="utf-8"))) if os.path.exists(p) else []


def main():
    with tempfile.TemporaryDirectory(prefix="calarge-") as T:
        exe = os.path.join(T, "ca_verify")
        subprocess.run(["cc", "-O3", "-pthread", "-o", exe, os.path.join(ROOT, "ca_verify.c")], check=True)
        td = os.path.join(T, "table")
        make_table(td)
        big, small, odd = oa(7, 8), oa(3, 4), oa(11, 12)
        one = "\n".join(" ".join(str(x + 1) for x in r) for r in odd) + "\n"
        head = " ".join("V%d" % (i + 1) for i in range(12)) + "\n"
        sub = submission(T, "big-1", [("CA_49_2_8_7.txt", big, 7, cs.canon_serialize(big)),
                                      ("CA_9_2_4_3.txt", small, 3, cs.canon_serialize(small)),
                                      ("CA_121_2_12_11.txt", odd, 11, head + one)])
        rc, txt = apply(sub, td, exe, os.path.join(T, "o1"), "--raw-base", URL)
        check(rc == 0, "the submission is entered", txt)
        rows = {r["N"]: r for r in records(td, "ca_table.csv")}
        ext = records(td, "EXTERNAL.csv")
        man = {m["N"]: m["file"] for m in records(td, "MANIFEST.csv")}
        stored = sorted(os.listdir(os.path.join(td, "arrays")))
        check(sorted(rows) == ["121", "49", "9"] and all(r["tier"] == "VERIFIED" for r in rows.values()),
              "three VERIFIED rows")
        check([e["location"] for e in ext] == [URL + "/submissions/big-1/CA_49_2_8_7.txt"]
              and ext[0]["sha256"] == rows["49"]["array_sha256"] and ext[0]["status"] == "verified",
              "the large array is in EXTERNAL.csv, at its file in the submission", str(ext))
        check(man == {"9": "CA_9_2_4_3.txt", "121": "CA_121_2_12_11.txt.gz"} and stored == sorted(man.values()),
              "the small array and the adjusted file are stored, the large one is not", str((man, stored)))
        path = os.path.join(T, ext[0]["location"][len(URL) + 1:])
        N, k, sha, _ = ea.canonicalize_stream(path, 7, os.path.join(T, "c.txt"))
        check((N, k, sha) == (49, 8, rows["49"]["array_sha256"]), "the file it names hashes to the row")
        crs = {c["array_sha256"]: c for c in records(td, "constant_rows.csv")}
        check(list(crs) == [rows["49"]["array_sha256"]] and crs[rows["49"]["array_sha256"]]["constant_rows"].isdigit(),
              "its constant rows are recorded", str(crs))

        here = os.getcwd()
        os.chdir(T)
        del C.problems[:]
        C.check_external(list(rows.values()), records(td, "MANIFEST.csv"))
        C.check_constant_rows(list(rows.values()), records(td, "MANIFEST.csv"))
        check(not C.problems, "consistency.py accepts it", str(C.problems))

        os.makedirs(C.CERTS)
        total, shared = C.check_sizes()
        same = os.path.getsize(os.path.join(C.ARRAYS, "CA_9_2_4_3.txt"))
        gz = os.path.getsize(os.path.join(C.ARRAYS, "CA_121_2_12_11.txt.gz"))
        check((total, shared) == (gz, same), "only the file that submissions/ does not hold counts as stored",
              str((total, shared, gz, same)))
        old, C.MAX_STORE_BYTES = C.MAX_STORE_BYTES, gz - 1
        del C.problems[:]
        C.check_sizes()
        check(len(C.problems) == 1 and "above the limit" in C.problems[0], "the limit still holds for what is added")
        C.MAX_STORE_BYTES = old
        del C.problems[:]
        os.chdir(here)

        sub = submission(T, "big-2", [("again.txt", big, 7, cs.canon_serialize(big))])
        rc, txt = apply(sub, td, exe, os.path.join(T, "o2"), "--raw-base", URL)
        check(rc == 1 and "duplicate" in txt, "the same array again is refused", txt)

        td2 = os.path.join(T, "t2", "table")
        make_table(td2)
        sub = submission(os.path.join(T, "t2"), "big-3", [("CA_49_2_8_7.txt", big, 7, cs.canon_serialize(big))])
        rc, txt = apply(sub, td2, exe, os.path.join(T, "o3"))
        check(rc == 0 and os.listdir(os.path.join(td2, "arrays")) == ["CA_49_2_8_7.txt.gz"]
              and not records(td2, "EXTERNAL.csv"), "without --raw-base it is stored as before", txt)
    print("\n%d passed, %d failed" % (RESULT[True], RESULT[False]))
    return 1 if RESULT[False] else 0


if __name__ == "__main__":
    sys.exit(main())
