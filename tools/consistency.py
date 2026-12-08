#!/usr/bin/env python3
"""consistency.py - checks that the table, its arrays and its documents agree.

    python3 tools/consistency.py --check          every check (exit 1 on any problem)
    python3 tools/consistency.py --check --pr     the checks that make sense on a pull
                                                  request (the generated counts are
                                                  refreshed only after merge, so they
                                                  are not compared there)
    python3 tools/consistency.py --write          rewrite the generated counts block in
                                                  table/README.md from the data
    --base REF (with --check)                     also check that the table is append-only
                                                  against the git revision REF: every row
                                                  there is still present, in the same
                                                  place, with its claim unchanged
    --guarantee-warn (with --check)               report a break of the section 4 guarantee,
                                                  or of the section 6 comparison of the
                                                  frame with derived.csv past the counted
                                                  range, as a GitHub ::warning:: instead of
                                                  a problem (the table-page workflow, so a
                                                  row already on main is still committed;
                                                  consistency.yml keeps it a problem)
    --no-proofs (with --check)                    do not rebuild construction certificates (the
                                                  table-page workflow: check_constructions.py has
                                                  just proved the ones it entered, a pull request
                                                  that changes the code proves the others, and the
                                                  nightly job proves them all)
    --full-certificates I/N (with --check)        rebuild the construction certificates of part I
                                                  of N (I = 0 to N-1) and run their proofs again,
                                                  whatever --base says (hours in all; the nightly
                                                  job of tests.yml runs every part)

Run from the repository root. Standard library only. The array files are
re-hashed by `tools/check_submission.py --selftest`, which the workflows run
beside this script; here the MANIFEST, the files and the table rows are
matched to each other, the table's structure is checked, the generated counts
are compared with the data, table/ca_frame.csv is compared with a fresh build of
tools/build_frame.py (not with --pr: it is regenerated after merge, like the counts), no
SCREENED, FAILED_PENDING_RECHECK or DISPUTED row is below the counted best at its point
(table/CONVENTIONS.md, section 4), no derived line of table/ca_frame.csv past the counted range
of its t and v has a line of table/derived.csv at a width k' >= k with a smaller N (section 6),
a counted row past the baseline's column range that sets a new counted value above a line of
derived.csv at a width k' >= k is reported as a ::warning:: on every run unless
table/above_rule_rows.csv lists it (section 6, version 1.4), and every relative link and repository path named
in the Markdown documents is checked to exist.
"""
import bisect
import collections
import math
import csv
import hashlib
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "table"))
from ca_table import counted, check_method, METHODS  # noqa: E402  (the one definition of the counted rows)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cphf_cert  # noqa: E402  (family identity, expansion rules, ARRAY_HASH_MAX_ENTRIES)
import correct_credit  # noqa: E402  (the log of credit corrections, table/CREDIT_CORRECTIONS.csv)
import build_frame  # noqa: E402  (table/ca_frame.csv and table/ca_table.csv.gz)
import priority  # noqa: E402  (table/priority.csv, CONVENTIONS.md section 9)

TABLE = "table/ca_table.csv"
MANIFEST = "table/MANIFEST.csv"
ARRAYS = "table/arrays"
CERTS = "table/certificates"
CERT_LIST = "table/certificates/CERTIFICATES.csv"
DERIVED = "table/derived.csv"
FRAME = "table/ca_frame.csv"
TABLE_GZ = "table/ca_table.csv.gz"
DERIVED_HEADER = ["t", "v", "k", "N", "lookup_N", "gain_pct", "law", "arithmetic", "round"]
DERIVED_LAWS = {"fuse", "derive", "add1", "comp", "CK", "CMTW34", "kRoux", "PCT", "DP2", "OD", "SM"}
EXTERNAL = "table/EXTERNAL.csv"
EXTERNAL_HEADER = ["sha256", "t", "v", "k", "N", "bytes", "location", "status",
                   "source_detail", "verify_stamp"]
EXTERNAL_HOSTS = ("zenodo.org", "github.com", "objects.githubusercontent.com")
CPHF_FAM = "table/cphf_families"
CPHF_FAM_LIST = "table/cphf_families/CPHF_FAMILIES.csv"
CPHF_FAM_HEADER = ["file", "t", "v", "k", "N", "family", "sha256", "family_sha256", "expansion", "array_sha256",
                   "relation", "check"]
CPHF_RELATION = re.compile(r"^rows( symbols \d+>\d+(,\d+>\d+)*)?$")
CERT_HEADER = ["file", "t", "v", "k", "N", "family", "sha256", "array_sha256", "check", "family_sha256",
               "expansion"]
README = "table/README.md"
CONS = "table/constructions"
CONS_LIST = "table/constructions/CONSTRUCTIONS.csv"
CONS_HEADER = ["file", "t", "v", "k", "N", "construction", "sha256", "array_sha256", "check", "stored"]
CONS_RECHECK_ENTRIES = 5 * 10 ** 7      # listings rebuilt here by tools/construction_cert.py up to this N k
# Checks of tools/construction_cert.py not repeated here for a certificate already in the table: the coverage
# proof of cyclo-1 runs ca_verify on its pair units, and at strength 5 and p near 1700 that takes minutes for one
# certificate. It ran when the certificate entered (tools/check_constructions.py). Here the array is rebuilt and
# compared with its listed sha256. The proof is run again in full when tools/construction_cert.py or ca_verify.c
# changed since --base.
CONS_RECHECK_SKIP = ("cyclo_coverage",)
CERT_CODE = ("tools/construction_cert.py", "ca_verify.c")
CERT_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEADER = ["t", "v", "k", "N", "tier", "source_id", "source_detail", "snapshot_id",
          "array_sha256", "verify_stamp", "entered", "notes", "lb", "lb_evidence",
          "construction", "builds_on", "family_sha256"]
REFERENCES = "table/references.csv"
MANIFEST_HEADER = ["file", "t", "v", "k", "N", "status", "sha256", "source_id",
                   "source_detail", "verify_stamp", "constant_rows", "status_at_entry"]
TIERS = {"CITED", "VERIFIED", "SCREENED", "FAILED_PENDING_RECHECK", "DISPUTED", "RETRACTED"}
# columns that state the claim and its evidence; once a row is in the table these
# never change (append-only). The free-text columns may be corrected in place.
FROZEN = ["t", "v", "k", "N", "tier", "source_id", "source_detail", "snapshot_id", "array_sha256",
          "verify_stamp", "entered", "family_sha256"]
CERT_STAMPS = ("repcheck ", "repcheck_pp ", "cphfcheck ")
MAX_FILE_BYTES = 50 * 1024 * 1024        # one array or certificate file
GZIP_ABOVE = int(os.environ.get("CA_GZIP_ABOVE", 1024 * 1024))  # a stored array above this size is gzip-compressed (check_submission.GZIP_ABOVE)
MAX_STORE_BYTES = 800 * 1000 * 1000      # what table/arrays and table/certificates add to submissions/
SOURCES = {"S1", "S4", "S5", "S6", "S7", "S8"}
BASELINE_ROWS = 13641
BASELINE_SNAPSHOT = "colbourn-2024-11-ug"
BEGIN = "<!-- generated by tools/consistency.py from the data; do not edit by hand -->"
END = "<!-- end of generated block -->"
# the scope of the table (submissions/README.md, "What the table covers"); the same limits as
# tools/check_submission.py, which refuses claims outside them
SCOPE_T = (2, 6)
SCOPE_T_BINARY = (7, 10)
SCOPE_V_MAX = 25
SCOPE_K_MAX = 100000


def in_scope(t, v, k):
    """True if (t, v, k) is inside the table's scope"""
    if SCOPE_T_BINARY[0] <= t <= SCOPE_T_BINARY[1]:
        return v == 2 and k <= SCOPE_K_MAX
    return SCOPE_T[0] <= t <= SCOPE_T[1] and v <= SCOPE_V_MAX and k <= SCOPE_K_MAX
HEX64 = re.compile(r"^[0-9a-f]{64}$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

problems = []


def problem(msg):
    problems.append(msg)


def load():
    raw = open(TABLE, "rb").read()
    rows = list(csv.DictReader(open(TABLE, newline="", encoding="utf-8")))
    man = list(csv.DictReader(open(MANIFEST, newline="", encoding="utf-8")))
    return raw, rows, man


def num(x):
    return float(x)


# ---------------------------------------------------------------- counts

def stair_min(pts, k):
    """smallest N among (k', N) with k' >= k"""
    best = None
    for kk, n in pts:
        if kk >= k and (best is None or n < best):
            best = n
    return best


def counts(rows, man):
    tiers = collections.Counter(r["tier"] for r in rows)
    status = collections.Counter(m["status_at_entry"] for m in man)
    msha = {m["sha256"] for m in man}
    cited = collections.defaultdict(list)
    full = collections.defaultdict(list)
    for r in rows:
        key = (r["t"], r["v"])
        if r["tier"] == "CITED" and r["source_id"] == "S1":
            cited[key].append((int(r["k"]), num(r["N"])))
    for r in counted(rows):
        full[(r["t"], r["v"])].append((int(r["k"]), num(r["N"])))
    nofile = [r for r in rows if r["tier"] == "VERIFIED" and r["array_sha256"] not in msha]
    nofile_src = collections.Counter(r["source_id"] for r in nofile)
    nofile_above = sum(1 for r in nofile
                       if num(r["N"]) > stair_min(full[(r["t"], r["v"])], int(r["k"])))
    # the frozen tables' eCAN and eCAK points are the baseline rows (CITED, S1);
    # compare the stair-step lookups over them alone with CITED (baseline and
    # literature) and VERIFIED rows together
    smaller_n = more_k = worse = 0
    for r in rows:
        if r["tier"] != "CITED" or r["source_id"] != "S1":
            continue
        key, k, n = (r["t"], r["v"]), int(r["k"]), num(r["N"])
        a, b = stair_min(cited[key], k), stair_min(full[key], k)
        if b < a:
            smaller_n += 1
        elif b > a:
            worse += 1
        ka = max(kk for kk, nn in cited[key] if nn <= n)
        kb = max(kk for kk, nn in full[key] if nn <= n)
        if kb > ka:
            more_k += 1
        elif kb < ka:
            worse += 1
    latest = max(r["entered"] for r in rows if DATE.match(r["entered"]))
    methods = collections.Counter(check_method(r) for r in rows if r["tier"] == "VERIFIED")
    by_family = sum(1 for r in rows if r["tier"] == "VERIFIED" and not r["array_sha256"]
                    and r.get("family_sha256"))
    return dict(methods=methods, by_family=by_family, rows=len(rows), tiers=tiers, arrays=len(man), status=status,
                nofile=len(nofile), nofile_src=nofile_src, nofile_above=nofile_above,
                points=sum(1 for r in rows if r["source_id"] == "S1"), smaller_n=smaller_n, more_k=more_k, worse=worse,
                latest=latest, frame=frame_counts(),
                big=sum(1 for r in rows if num(r["N"]) > 2 ** 31 - 1))


def frame_counts():
    """Counts of table/ca_frame.csv that table/README.md quotes (since 2026-11-10 generated here, not
    written by hand): lines, derived lines, workings with add1 (and at t = 3), workings that mix two
    kinds of step, VERIFIED row lines with get none, CITED row lines that take get from a tied VERIFIED
    row. None when the frame file is missing."""
    if not os.path.isfile(FRAME):
        return None
    with open(FRAME, newline="", encoding="utf-8") as f:
        fr = list(csv.DictReader(f))
    der = [x for x in fr if x["basis"] == "derived"]

    def steps(w):
        m = re.search(r"((?::(?:fuse|derive|add1))+)$", w)
        return set(re.findall(r"fuse|derive|add1", m.group(1))) if m else set()
    add1 = [x for x in der if "add1" in steps(x["construction"])]
    return dict(lines=len(fr), derived=len(der), add1=len(add1),
                add1_t3=sum(1 for x in add1 if x["t"] == "3"),
                mixed=sum(1 for x in der if len(steps(x["construction"])) > 1),
                verified_none=sum(1 for x in fr if x["basis"] == "row" and x["tier"] == "VERIFIED"
                                  and x["get"] == "none"),
                cited_get=sum(1 for x in fr if x["basis"] == "row" and x["tier"] == "CITED"
                              and x["get"] != "none"))


def fmt(n):
    return "{:,}".format(n)


def block(c):
    t = c["tiers"]
    tier_txt = ", ".join("%s %s" % (k, fmt(t[k])) for k in
                         ("CITED", "VERIFIED", "SCREENED", "FAILED_PENDING_RECHECK", "DISPUTED",
                          "RETRACTED") if t[k])
    src = ", ".join("%s %s" % (k, fmt(v)) for k, v in sorted(c["nofile_src"].items()))
    lines = [
        BEGIN,
        "Counts as of %s, the latest entry date in the table:" % c["latest"],
        "",
        "- rows: %s (%s)" % (fmt(c["rows"]), tier_txt),
        "- arrays on file: %s (%s equal the best-known size for their parameters at "
        "entry, %s are smaller than the November 2024 snapshot's recorded best%s)"
        % (fmt(c["arrays"]), fmt(c["status"]["equals_best"]), fmt(c["status"]["exceeds_snapshot"]),
           "".join(", %s %s %s" % (fmt(c["status"][st]), "is" if c["status"][st] == 1 else "are", what)
                   for st, what in (("above_snapshot", "larger than a snapshot value that has a DISPUTED row"),
                                    ("above_best", "larger than the best known size at entry, entered "
                                                   "through the submission check"),
                                    ("screened", "screened, not verified in full"))
                   if c["status"][st])),
        "- VERIFIED rows by how they were checked: %s" % ", ".join(
            "%s %s" % (m, fmt(c["methods"][m])) for m in METHODS if c["methods"][m]),
        "- VERIFIED rows without a stored array: %s (%s), %s of them above the best "
        "known size%s" % (fmt(c["nofile"]), src, fmt(c["nofile_above"]),
                          "; %s identified by their family, array not hashed" % fmt(c["by_family"])
                          if c["by_family"] else ""),
        "- against the frozen tables at their %s points, the lookups over CITED and "
        "VERIFIED rows give a smaller N at %s and more columns at %s, and a worse "
        "value at %s" % (fmt(c["points"]), fmt(c["smaller_n"]), fmt(c["more_k"]), fmt(c["worse"])),
    ]
    lines.append("- rows whose N is above 2^31 - 1, the largest 32-bit integer (so "
                 "table/ca_table.R reads N as numeric): %s" % fmt(c["big"]))
    fc = c.get("frame")
    if fc:
        lines.append(
            "- frame file `ca_frame.csv`: %s lines, %s of them derived; add1 is in the working of %s "
            "derived lines (%s at t = 3), and %s workings mix two kinds of step; get is none on %s "
            "VERIFIED row lines (arrays the table cannot point to), and %s CITED row lines take get "
            "from a VERIFIED row tied at their step"
            % (fmt(fc["lines"]), fmt(fc["derived"]), fmt(fc["add1"]), fmt(fc["add1_t3"]), fmt(fc["mixed"]),
               fmt(fc["verified_none"]), fmt(fc["cited_get"])))
    lines.append(END)
    return "\n".join(lines)


def current_block(text):
    i, j = text.find(BEGIN), text.find(END)
    if i < 0 or j < 0 or j < i:
        return None, i, j
    return text[i:j + len(END)], i, j + len(END)


# ---------------------------------------------------------------- checks

def hashless_ok(r):
    """A VERIFIED or SCREENED certificate row may leave array_sha256 empty (since 2026-11-02) when
    its array has more than cphf_cert.ARRAY_HASH_MAX_ENTRIES entries: its stamp is a cphfcheck stamp
    saying "array not hashed" and its family_sha256 is listed in CERTIFICATES.csv (checked in
    check_certificates below)."""
    try:
        big = int(r["N"]) * int(r["k"]) > cphf_cert.ARRAY_HASH_MAX_ENTRIES
    except ValueError:
        return False
    return (r["tier"] in ("VERIFIED", "SCREENED") and big and not r["array_sha256"]
            and r["verify_stamp"].startswith("cphfcheck ") and "array not hashed" in r["verify_stamp"]
            and bool(HEX64.match(r.get("family_sha256") or "")))


def check_structure(raw, rows, man):
    first = raw.split(b"\n", 1)[0].rstrip(b"\r").decode("utf-8")
    if first.split(",") != HEADER:
        problem("%s: header is %s, expected %s" % (TABLE, first, ",".join(HEADER)))
    nl, crlf = raw.count(b"\n"), raw.count(b"\r\n")
    if nl != crlf:
        problem("%s: mixed line endings (%d lines, %d with CRLF); the file is CRLF throughout"
                % (TABLE, nl, crlf))
    if not raw.endswith(b"\r\n"):
        problem("%s: does not end with CRLF" % TABLE)
    mraw = open(MANIFEST, "rb").read()
    if b"\r" in mraw:
        problem("%s: contains CR characters; the file is LF throughout" % MANIFEST)
    if list(man[0].keys()) != MANIFEST_HEADER if man else True:
        problem("%s: header differs from %s" % (MANIFEST, ",".join(MANIFEST_HEADER)))
    seen = collections.Counter()
    for i, r in enumerate(rows, start=2):
        where = "%s line %d" % (TABLE, i)
        if r["tier"] not in TIERS:
            problem("%s: unknown tier %r" % (where, r["tier"]))
        if r["source_id"] not in SOURCES:
            problem("%s: unknown source_id %r" % (where, r["source_id"]))
        for f in ("t", "v", "k"):
            if not r[f].isdigit():
                problem("%s: %s is not a positive integer: %r" % (where, f, r[f]))
        if not re.fullmatch(r"\d+", r["N"] or ""):
            problem("%s: N is not an integer: %r" % (where, r["N"]))
        elif all(r[f].isdigit() for f in ("t", "v", "k")) and not in_scope(int(r["t"]), int(r["v"]), int(r["k"])):
            problem("%s: t=%s v=%s k=%s is outside the table's scope (strengths %d to %d with alphabets up to %d, "
                    "binary arrays at strengths %d to %d, widths up to %d; submissions/README.md)"
                    % (where, r["t"], r["v"], r["k"], SCOPE_T[0], SCOPE_T[1], SCOPE_V_MAX, SCOPE_T_BINARY[0],
                       SCOPE_T_BINARY[1], SCOPE_K_MAX))
        if not DATE.match(r["entered"]):
            problem("%s: entered is not a date: %r" % (where, r["entered"]))
        fam = r.get("family_sha256") or ""
        if fam and not HEX64.match(fam):
            problem("%s: family_sha256 %r is not 64 lower-case hex digits" % (where, fam[:20]))
        if fam and r["tier"] not in ("VERIFIED", "SCREENED", "RETRACTED"):
            problem("%s: a %s row with a family_sha256" % (where, r["tier"]))
        if fam and r["tier"] in ("VERIFIED", "SCREENED") and not r["verify_stamp"].startswith(CERT_STAMPS):
            problem("%s: family_sha256 on a row not checked through a certificate" % where)
        if r["tier"] in ("VERIFIED", "SCREENED", "FAILED_PENDING_RECHECK"):
            if not HEX64.match(r["array_sha256"]) and not hashless_ok(r):
                problem("%s: %s row without a sha256" % (where, r["tier"]))
            if not r["verify_stamp"]:
                problem("%s: %s row without a verify_stamp" % (where, r["tier"]))
        if r["tier"] in ("VERIFIED", "SCREENED") and not r["construction"]:
            problem("%s: %s row without a construction" % (where, r["tier"]))
        if r["lb"] or r["lb_evidence"]:
            problem("%s: lb and lb_evidence are reserved and empty in this version" % where)
        seen[tuple(r.values())] += 1
    for row, n in seen.items():
        if n > 1:
            problem("%s: a row appears %d times: %s" % (TABLE, n, ",".join(row)[:120]))
    s1 = [r for r in rows if r["source_id"] == "S1"]
    if len(s1) != BASELINE_ROWS or any(r["tier"] != "CITED" or r["snapshot_id"] != BASELINE_SNAPSHOT for r in s1):
        problem("%s: the baseline must be %d S1 rows, tier CITED, snapshot %s (found %d S1 rows)"
                % (TABLE, BASELINE_ROWS, BASELINE_SNAPSHOT, len(s1)))
    # a CITED row outside the baseline cites the literature (S7, since 2026-10-25): a DOI
    # or arXiv id as snapshot_id, no array fields, and notes that credit the paper. A report with
    # neither (since 2026-11-30) is named report:<number>, and that exact id must be the doi column
    # of a reference in references.csv, so the row is dated by its line in priority.csv
    with open(REFERENCES, newline="", encoding="utf-8") as f:
        report_ids = {x["doi"].strip() for x in csv.DictReader(f) if x["doi"].strip().startswith("report:")}
    for r in rows:
        if r["tier"] == "CITED" and r["source_id"] != "S1":
            key = ",".join((r["t"], r["v"], r["k"], r["N"]))
            snap = r["snapshot_id"]
            if r["source_id"] != "S7" or not (re.match(r"(doi:10\.|arXiv:)", snap) or snap in report_ids):
                problem("%s: CITED row %s outside the baseline must be S7 with a DOI, an arXiv id or a report: id "
                        "of references.csv as snapshot_id" % (TABLE, key))
            if r["array_sha256"] or r["verify_stamp"]:
                problem("%s: CITED row %s has array fields" % (TABLE, key))
            if "credit: " not in r["notes"] or not r["construction"].strip() or not r["source_detail"].strip():
                problem("%s: CITED row %s needs a credit in its notes, a source_detail and a construction"
                        % (TABLE, key))


def check_builds_on(rows):
    """table/references.csv is well formed (header, unique ids, keywords that
    compile, a reference for every id), and every builds_on in the table lists
    only its ids and 'new' followed by a link (tools/builds_on.py)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
    import builds_on
    try:
        with open(REFERENCES, newline="", encoding="utf-8") as f:
            rd = csv.DictReader(f)
            if rd.fieldnames != builds_on.HEADER:
                problem("%s: header is %s, expected %s" % (REFERENCES, rd.fieldnames, builds_on.HEADER))
                return
            ids = collections.Counter()
            for i, r in enumerate(rd, start=2):
                ids[r["id"]] += 1
                if not builds_on.ID_RE.match(r["id"]):
                    problem("%s line %d: id %r is not lowercase words joined by hyphens"
                            % (REFERENCES, i, r["id"]))
                if not r["reference"].strip():
                    problem("%s line %d: id %s has no reference" % (REFERENCES, i, r["id"]))
                try:
                    re.compile(r["keywords"])
                except re.error as e:
                    problem("%s line %d: keywords do not compile (%s)" % (REFERENCES, i, e))
            for rid, n in ids.items():
                if n > 1:
                    problem("%s: id %s appears %d times" % (REFERENCES, rid, n))
    except OSError as e:
        problem("%s: cannot read (%s)" % (REFERENCES, e))
        return
    refs = builds_on.load(os.path.dirname(REFERENCES))
    bad = collections.Counter()
    for r in rows:
        if r["builds_on"]:
            _, _, errs = builds_on.parse(r["builds_on"], refs)
            for e in errs:
                bad[e] += 1
    for e, n in bad.items():
        problem("%s: builds_on in %d row%s: %s" % (TABLE, n, "" if n == 1 else "s", e))


def check_lower_bounds(rows):
    """table/lower_bounds.csv (tools/lower_bounds.py, DECISIONS F19): the header, the reference ids, no
    bound above any row's N, every (t, v, k) of the table covered (a warning, since new rows need a
    regeneration), and the closed steps judged per stair step of the frame, each with a VERIFIED array of
    exactly that size."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
    import lower_bounds as lbm
    path = os.path.join(os.path.dirname(TABLE), "lower_bounds.csv")
    try:
        header, lb = lbm.load(path)
    except OSError as e:
        problem("%s: cannot read (%s)" % (path, e))
        return
    if header != lbm.HEADER:
        problem("%s: header is %s, expected %s" % (path, header, lbm.HEADER))
        return
    with open(REFERENCES, newline="", encoding="utf-8") as f:
        ids = {r["id"] for r in csv.DictReader(f)}
    for r in lb:
        for rid in filter(None, r[7].split(";")):
            if rid not in ids:
                problem("%s: reference id %s (t=%d v=%d k=%d..%d) is not in %s"
                        % (path, rid, r[0], r[1], r[2], r[3], REFERENCES))
    by_tv = lbm.index(lb)
    for (t, v), rs in by_tv.items():                  # every k covered once, and the bound proven at every k
        for a, b in zip(rs, rs[1:]):
            if b[2] != a[3] + 1:
                problem("%s: t=%d v=%d ranges %d..%d and %d..%d leave a gap or overlap" % (path, t, v, a[2], a[3], b[2], b[3]))
            if b[4] < a[4]:
                problem("%s: t=%d v=%d bound decreases from %d to %d at k=%d" % (path, t, v, a[4], b[4], b[2]))
        for r in rs:                                  # both ends recomputed; the bound does not decrease in k,
            for k in {r[2], r[3]}:                    # so equal ends hold it at every k between them
                got = lbm.lower_bound(t, k, v)
                if got[:3] != (r[4], r[5], r[7]):
                    problem("%s: t=%d v=%d k=%d says %d (%s; %s), the rules give %d (%s; %s)"
                            % (path, t, v, k, r[4], r[5], r[7], got[0], got[1], got[2]))
    uncovered = set()
    above = 0
    for r in rows:
        t, v, k, n = int(r["t"]), int(r["v"]), int(r["k"]), int(r["N"])
        b = lbm.lookup(by_tv, t, v, k)
        if b is None:
            uncovered.add((t, v, k))
        elif b > n:
            above += 1
            problem("%s: bound %d above the table at t=%d v=%d k=%d N=%d (%s)" % (path, b, t, v, k, n, r["source_id"]))
    if uncovered:
        warning("%s: %d (t, v, k) of the table have no bound yet; run python3 tools/lower_bounds.py"
                % (path, len(uncovered)))
    frame = {}
    for r in csv.DictReader(open(FRAME, newline="", encoding="utf-8")):   # every frame line covered, with the
        t, v, k = int(r["t"]), int(r["v"]), int(r["k"])                     # frame's own lb and lb_reference
        frame[(t, v, k)] = int(r["N"])
        hit = next((x for x in by_tv.get((t, v), ()) if x[2] <= k <= x[3]), None)
        if hit is None:
            problem("%s: no range covers the frame line t=%d v=%d k=%d; run python3 tools/lower_bounds.py" % (path, t, v, k))
        elif r.get("lb") and (str(hit[4]), hit[5], hit[7]) != (r["lb"], r["lb_rule"], r["lb_reference"]):
            problem("%s: t=%d v=%d k=%d gives %d (%s; %s), the frame %s (%s; %s)"
                    % (path, t, v, k, hit[4], hit[5], hit[7], r["lb"], r["lb_rule"], r["lb_reference"]))
    ver = lbm.verified_sizes(TABLE)
    closed = lbm.closed_steps(lb, FRAME, TABLE)
    for t, v, k, n in closed:
        if frame.get((t, v, k)) != n:
            problem("closed step t=%d v=%d k=%d N=%d is not a stair step of %s" % (t, v, k, n, FRAME))
        if not any(kk >= k and nn == n for kk, nn in ver.get((t, v), ())):
            problem("closed step t=%d v=%d k=%d N=%d has no VERIFIED array of that size" % (t, v, k, n))
    return len(closed)


def check_disputed(rows, man):
    """A DISPUTED row (defined 2026-10-23) disputes one CITED row: it carries the
    same t, v, k, N, at most one DISPUTED row per CITED row, it is not part of the
    baseline (source_id other than S1), and it has notes saying what failed, the
    recipe that was checked (source_detail) and a construction. An above_snapshot
    array is kept only beside a disputed entry: at its t, v, k the stair-step
    value over the baseline rows (CITED, S1) is a disputed row, and the array is larger."""
    cited = {(r["t"], r["v"], r["k"], r["N"]) for r in rows if r["tier"] == "CITED"}
    disputed = [r for r in rows if r["tier"] == "DISPUTED"]
    dkeys = collections.Counter((r["t"], r["v"], r["k"], r["N"]) for r in disputed)
    for key, n in dkeys.items():
        if n > 1:
            problem("%s: %d DISPUTED rows for the CITED row %s; one is enough"
                    % (TABLE, n, ",".join(key)))
    for r in disputed:
        key = (r["t"], r["v"], r["k"], r["N"])
        if key not in cited:
            problem("%s: DISPUTED row %s matches no CITED row" % (TABLE, ",".join(key)))
        if r["source_id"] == "S1":
            problem("%s: DISPUTED row %s has source S1; the baseline rows are CITED only"
                    % (TABLE, ",".join(key)))
        for f in ("notes", "source_detail", "construction"):
            if not r[f].strip():
                problem("%s: DISPUTED row %s without %s" % (TABLE, ",".join(key), f))
    cited_tv = collections.defaultdict(list)
    for r in rows:
        if r["tier"] == "CITED" and r["source_id"] == "S1":
            cited_tv[(r["t"], r["v"])].append(r)
    for m in man:
        if m["status_at_entry"] != "above_snapshot":
            continue
        cand = [r for r in cited_tv[(m["t"], m["v"])] if int(r["k"]) >= int(m["k"])]
        best = min((int(r["N"]) for r in cand), default=None)
        ok = (best is not None and int(m["N"]) > best and
              any(int(r["N"]) == best and (r["t"], r["v"], r["k"], r["N"]) in dkeys for r in cand))
        if not ok:
            problem("%s: %s is above_snapshot, but the snapshot's stair-step value at its t, v, k is "
                    "not a disputed row smaller than it" % (MANIFEST, m["file"]))


SOURCE_CHECKS_FROM = "2026-11-30"


def check_source_checks():
    """table/source_checks.csv (date,t,v,k,N,new,checked): every change of the earliest known source of a step
    logged in table/source_changes.csv from SOURCE_CHECKS_FROM on, where the credit moves from one source to
    a CITED row (a published source the maintainer entered), needs a line naming the same step and new id whose
    checked column says which earlier results were read before the move: the source's own citations of prior
    bounds at that size, or why none apply. A credit does not move on a transcription or a later table alone.
    Moves to a submitted array (dated by its pull request) need no line: they happen on their own when an
    earlier-opened pull request is merged later. Every line of source_checks.csv must match a logged move."""
    tdir = os.path.dirname(TABLE)
    changes = os.path.join(tdir, "source_changes.csv")
    checks = os.path.join(tdir, "source_checks.csv")
    if not os.path.exists(changes):
        return
    have = {}
    if os.path.exists(checks):
        with open(checks, newline="", encoding="utf-8") as f:
            rd = csv.DictReader(f)
            if rd.fieldnames != ["date", "t", "v", "k", "N", "new", "checked"]:
                problem("%s: header is %s, expected date,t,v,k,N,new,checked" % (checks, rd.fieldnames))
                return
            for n, r in enumerate(rd, 2):
                if not (r["checked"] or "").strip():
                    problem("%s: line %d has an empty checked column" % (checks, n))
                have[(r["t"], r["v"], r["k"], r["N"], r["new"])] = r
    tier, seen = {}, collections.Counter()
    with open(TABLE, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            p = (int(r["t"]), int(r["v"]), int(r["k"]))
            seen[p] += 1
            tier["t%d-v%d-k%d-%d" % (p + (seen[p],))] = r["tier"]
    logged = set()
    with open(changes, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            key = (r["t"], r["v"], r["k"], r["N"], r["new"])
            logged.add(key)
            if r["date"] < SOURCE_CHECKS_FROM or not (r["old"] or "").strip():
                continue
            if not any(tier.get(x) == "CITED" for x in (r["cause"] or "").split(";")):
                continue
            if key not in have:
                problem("%s: the earliest known source of t=%s v=%s k=%s N=%s moved from %s to %s on %s with no "
                        "line in %s saying which earlier results were read first"
                        % (changes, r["t"], r["v"], r["k"], r["N"], r["old"], r["new"], r["date"], checks))
    for key in have:
        if key not in logged:
            problem("%s: line for t=%s v=%s k=%s N=%s new=%s matches no move in %s" % ((checks,) + key + (changes,)))


def check_retracted(rows):
    """A RETRACTED row names at least one VERIFIED or SCREENED row by t, v, k, N, array_sha256 and
    family_sha256 (a row identified by its family alone has an empty array_sha256), is not from the
    baseline, and says in its notes what was found. It retracts every row with that key: a VERIFIED row
    upgraded from SCREENED has its SCREENED twin, and the same array entered twice is one array."""
    targets = collections.Counter((r["t"], r["v"], r["k"], r["N"], r["array_sha256"], r.get("family_sha256") or "")
                                  for r in rows if r["tier"] in ("VERIFIED", "SCREENED"))
    seen = collections.Counter()
    for r in rows:
        if r["tier"] != "RETRACTED":
            continue
        key = (r["t"], r["v"], r["k"], r["N"], r["array_sha256"], r.get("family_sha256") or "")
        seen[key] += 1
        name = ",".join(key[:4])
        if not HEX64.match(r["array_sha256"]) and not (not r["array_sha256"] and HEX64.match(key[5])):
            problem("%s: RETRACTED row %s must give the array_sha256 (or, for a row identified by its "
                    "family, the family_sha256) of the row it retracts" % (TABLE, name))
        elif targets[key] < 1:
            problem("%s: RETRACTED row %s matches no VERIFIED or SCREENED row; it must match at least one"
                    % (TABLE, name))
        if r["source_id"] == "S1":
            problem("%s: RETRACTED row %s has source S1" % (TABLE, name))
        if not r["notes"].strip():
            problem("%s: RETRACTED row %s needs notes saying what was found and how" % (TABLE, name))
    for key, n in seen.items():
        if n > 1:
            problem("%s: %d RETRACTED rows for %s; one is enough" % (TABLE, n, ",".join(key[:4])))


UPGRADE_MARK = re.compile(r"exact check of the SCREENED row of (\d{4}-\d{2}-\d{2}), requested in "
                          r"submissions/([A-Za-z0-9._-]+) by ")
UPGRADE_SAME = ["t", "v", "k", "N", "source_id", "source_detail", "snapshot_id", "array_sha256", "family_sha256"]


def check_upgrades(rows):
    """A VERIFIED row entered by an upgrade request (tools/check_upgrades.py, since 2026-11-02; its
    notes say "exact check of the SCREENED row of DATE, requested in submissions/SLUG by ...") stands
    beside exactly one SCREENED row with the same claim (t, v, k, N, source, snapshot,
    array_sha256, family_sha256) entered on DATE, and is the only such VERIFIED row."""
    n = 0
    for r in rows:
        if r["tier"] != "VERIFIED":
            continue
        m = UPGRADE_MARK.search(r["notes"])
        if not m:
            continue
        n += 1
        key = tuple(r.get(c) or "" for c in UPGRADE_SAME)
        name = ",".join(key[:4])
        scr = [x for x in rows if x["tier"] == "SCREENED" and tuple(x.get(c) or "" for c in UPGRADE_SAME) == key]
        if len(scr) != 1 or scr[0]["entered"] != m.group(1):
            problem("%s: upgrade row %s matches %d SCREENED rows of %s with the same claim; it must match exactly one"
                    % (TABLE, name, len(scr), m.group(1)))
        ver = [x for x in rows if x["tier"] == "VERIFIED" and tuple(x.get(c) or "" for c in UPGRADE_SAME[:4]) == key[:4]
               and (x["array_sha256"], x.get("family_sha256") or "") == key[7:]]
        if len(ver) != 1:
            problem("%s: upgrade row %s is one of %d VERIFIED rows of the same array" % (TABLE, name, len(ver)))
    return n


_SHA = {}


def file_sha(path):
    if path not in _SHA:
        _SHA[path] = hashlib.sha256(open(path, "rb").read()).hexdigest()
    return _SHA[path]


def submission_files():
    """{size in bytes: paths} of the files under submissions/"""
    out = collections.defaultdict(list)
    for d, _, names in os.walk("submissions"):
        for n in names:
            p = os.path.join(d, n)
            if os.path.isfile(p) and not os.path.islink(p):
                out[os.path.getsize(p)].append(p)
    return out


def check_sizes():
    """No stored array or certificate file above MAX_FILE_BYTES, and what the store adds to the
    repository under MAX_STORE_BYTES (GitHub refuses files over 100 MB and slows down
    well before 1 GB; larger arrays go to the Zenodo release archive). A stored file whose bytes are
    those of a file under submissions/ adds nothing: git keeps one copy of the same content."""
    total, shared = 0, 0
    same = submission_files()
    for d in (ARRAYS, CERTS):
        for name in sorted(os.listdir(d)):
            path = os.path.join(d, name)
            if not os.path.isfile(path):
                continue
            size = os.path.getsize(path)
            if size in same and file_sha(path) in {file_sha(p) for p in same[size]}:
                shared += size
            else:
                total += size
            if size > MAX_FILE_BYTES:
                problem("%s is %.1f MiB; files above %d MiB go to the release archive, not the repository"
                        % (path, size / 1048576, MAX_FILE_BYTES // 1048576))
            if d == ARRAYS and not name.endswith(".gz") and size > GZIP_ABOVE:
                problem("%s is %.1f MiB of plain text; arrays above 1 MiB are stored gzip-compressed (.txt.gz, "
                        "check_submission.write_array) and named so in MANIFEST.csv" % (path, size / 1048576))
    if total > MAX_STORE_BYTES:
        problem("%s and %s add %.0f MB to the repository, above the limit of %d MB; move the largest "
                "arrays to the release archive" % (ARRAYS, CERTS, total / 1e6, MAX_STORE_BYTES // 1000000))
    return total, shared


def family_fill_ok(a, b):
    """The one change allowed in a FROZEN column of an existing row: family_sha256 going from empty
    to the family_sha256 of a CERTIFICATES.csv listing of that row (same t, v, k, N and
    array_sha256; table/README.md, "written into existing rows"). The column is new (2026-11-02), so
    the certificate rows entered before it get their value once; a value once set never changes."""
    if (a.get("family_sha256") or "") or not b.get("family_sha256"):
        return False
    if b["tier"] not in ("VERIFIED", "SCREENED") or not b["verify_stamp"].startswith(CERT_STAMPS):
        return False
    if not os.path.exists(CERT_LIST):
        return False
    certs = list(csv.DictReader(open(CERT_LIST, newline="", encoding="utf-8")))
    return any(c.get("family_sha256") == b["family_sha256"] and c["array_sha256"] and cert_matches(c, b)
               for c in certs)


def base_row_count(base):
    """number of table rows at git revision base (None if it cannot be read; append-only reports that)"""
    try:
        old = subprocess.run(["git", "show", "%s:%s" % (base, TABLE)], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, check=True).stdout.decode("utf-8")
    except (subprocess.CalledProcessError, OSError):
        return None
    return len(list(csv.DictReader(old.splitlines())))


def check_append_only(base):
    """Every row of the table at git revision `base` is still there, in the same
    position, with the same FROZEN columns; new rows are only appended. The one exception is
    family_sha256 filled once in a certificate row (family_fill_ok)."""
    try:
        old = subprocess.run(["git", "show", "%s:%s" % (base, TABLE)], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, check=True).stdout.decode("utf-8")
    except (subprocess.CalledProcessError, OSError) as e:
        problem("append-only check: cannot read %s at %s (%s)" % (TABLE, base,
                getattr(e, "stderr", b"").decode("utf-8", "replace").strip() or e))
        return 0
    old_rows = list(csv.DictReader(old.splitlines()))
    new_rows = list(csv.DictReader(open(TABLE, newline="", encoding="utf-8")))
    if len(new_rows) < len(old_rows):
        problem("%s has %d rows, fewer than the %d at %s; rows are never removed"
                % (TABLE, len(new_rows), len(old_rows), base))
    changed = 0
    for i, (a, b) in enumerate(zip(old_rows, new_rows), 2):
        # a column added later (family_sha256, 2026-11-02) is empty in the rows of an older table
        diff = [c for c in FROZEN if (a.get(c) or "") != (b.get(c) or "")]
        if diff == ["family_sha256"] and family_fill_ok(a, b):
            diff = []
        if diff:
            changed += 1
            if changed <= 20:
                problem("%s line %d: %s changed since %s; rows are append-only (a correction is a new row)"
                        % (TABLE, i, ", ".join(diff), base))
    if changed > 20:
        problem("%s: %d existing rows changed since %s in all" % (TABLE, changed, base))
    # the credit fields (notes, construction, builds_on) of an existing row change only with
    # a line in table/CREDIT_CORRECTIONS.csv (tools/correct_credit.py)
    try:
        for p in correct_credit.unlogged_changes(old_rows, new_rows, os.path.dirname(TABLE)):
            problem(p)
    except SystemExit as e:
        problem(str(e))
    return len(new_rows) - len(old_rows)


def cert_matches(c, r):
    """a CERTIFICATES.csv listing and a table row stand for the same array: same t, v, k, N, and the
    same array_sha256, or (array not hashed) both identified by the same family_sha256"""
    if (r["t"], r["v"], r["k"], r["N"]) != (c["t"], c["v"], c["k"], c["N"]):
        return False
    if r.get("family_sha256") and r["family_sha256"] != c.get("family_sha256"):
        return False
    if c["array_sha256"]:
        return r["array_sha256"] == c["array_sha256"]
    return not r["array_sha256"] and bool(r.get("family_sha256")) and r["family_sha256"] == c.get("family_sha256")


def check_certificates(rows):
    """A certificate (since 2026-10-28) stands for an array too large to store: a covering perfect
    hash family, listed in CERTIFICATES.csv with its own SHA-256, the SHA-256 of the array it expands
    to (empty above 10^12 entries, since 2026-11-02), the check, its family_sha256 (the SHA-256 of
    the canonical serialization cphf1, recomputed here from the file) and the expansion rule (whose
    size must be the listed N and v). Every file of the folder is listed, every listed file is there
    with that hash, no family is listed under two files, and each listing belongs to a VERIFIED or
    SCREENED row (by array_sha256, or by family_sha256 when the array is not hashed), and back."""
    import hashlib
    if not os.path.isdir(CERTS):
        return
    if not os.path.exists(CERT_LIST):
        problem("%s/ has no CERTIFICATES.csv" % CERTS)
        return
    certs = list(csv.DictReader(open(CERT_LIST, newline="", encoding="utf-8")))
    if certs and list(certs[0].keys()) != CERT_HEADER:
        problem("%s: header differs from %s" % (CERT_LIST, ",".join(CERT_HEADER)))
        return
    files = set(os.listdir(CERTS)) - {"CERTIFICATES.csv"}
    listed = collections.Counter(c["file"] for c in certs)
    for f in sorted(files - set(listed)):
        problem("%s/%s is not listed in %s" % (CERTS, f, CERT_LIST))
    # a certificate may be listed again for an array derived from it by fusing symbols (family
    # "... fused ..."), and once more when a family entered as SCREENED is later checked exactly;
    # never twice as itself with the same kind of check
    plain = collections.Counter((c["file"], "screened" if "screened" in c["check"] else "exact")
                                for c in certs if "fused" not in c["family"])
    fam_files = collections.defaultdict(set)
    fam_cache = {}
    for c in certs:
        kind = "screened" if "screened" in c["check"] else "exact"
        if plain[(c["file"], kind)] > 1 or ("fused" in c["family"]
                                            and plain[(c["file"], "exact")] + plain[(c["file"], "screened")] < 1):
            problem("%s: %s listed more than once as itself, or a fused listing without its own"
                    % (CERT_LIST, c["file"]))
        path = os.path.join(CERTS, c["file"])
        if not os.path.exists(path):
            problem("%s: %s is listed but not in %s/" % (CERT_LIST, c["file"], CERTS))
            continue
        if hashlib.sha256(open(path, "rb").read()).hexdigest() != c["sha256"]:
            problem("%s: %s does not have the listed sha256" % (CERT_LIST, c["file"]))
        if c["array_sha256"] and not HEX64.match(c["array_sha256"]):
            problem("%s: %s: array_sha256 is not 64 hex digits" % (CERT_LIST, c["file"]))
        m = re.match(r"^CPHF\((\d+); (\d+), (\d+), (\d+)\)", c["family"])
        if not m or not HEX64.match(c["family_sha256"] or ""):
            problem("%s: %s: family %r or family_sha256 not readable" % (CERT_LIST, c["file"], c["family"][:40]))
            continue
        n, k, q, t = (int(x) for x in m.groups())
        try:
            if (c["file"], q, t) not in fam_cache:
                fam_cache[(c["file"], q, t)] = cphf_cert.family_identity(path, q, t)
            fsha, fn, fk, _ = fam_cache[(c["file"], q, t)]
            if (fn, fk) != (n, k) or str(k) != c["k"]:
                problem("%s: %s is a %d x %d family, listed as %s" % (CERT_LIST, c["file"], fn, fk, c["family"]))
            if fsha != c["family_sha256"]:
                problem("%s: %s: family_sha256 is not the hash of its cphf1 serialization" % (CERT_LIST, c["file"]))
            fam_files[fsha].add(c["file"])
            pairs = cphf_cert.rule_pairs(c["expansion"])
            if pairs:
                prob = cphf_cert.pairs_problem(cphf_cert.read_family(path, q, t), q, t, pairs)
                if prob:
                    problem("%s: %s: expansion %s, but %s" % (CERT_LIST, c["file"], c["expansion"], prob))
            N, v = cphf_cert.expansion_runs(c["expansion"], n, q, t)
            if (str(N), str(v)) != (c["N"], c["v"]):
                problem("%s: %s: expansion %s gives N=%d, v=%d, listed N=%s, v=%s"
                        % (CERT_LIST, c["file"], c["expansion"], N, v, c["N"], c["v"]))
            if not c["array_sha256"] and N * k <= cphf_cert.ARRAY_HASH_MAX_ENTRIES:
                problem("%s: %s: array not hashed, but it has only %d entries" % (CERT_LIST, c["file"], N * k))
        except (cphf_cert.CertError, OSError, UnicodeDecodeError) as e:
            problem("%s: %s: %s" % (CERT_LIST, c["file"], e))
        match = [r for r in rows if r["tier"] in ("VERIFIED", "SCREENED") and cert_matches(c, r)]
        if not match:
            problem("%s: %s has no VERIFIED or SCREENED row with the same t, v, k, N and array_sha256 "
                    "(or family_sha256)" % (CERT_LIST, c["file"]))
        elif (match[0]["verify_stamp"].startswith(CERT_STAMPS)
              and not any(c["check"].startswith(x["verify_stamp"].split(" (")[0]) for x in match)):
            problem("%s: %s: the check %r does not start with the row's stamp %r"
                    % (CERT_LIST, c["file"], c["check"][:40], match[0]["verify_stamp"]))
    for f, names in fam_files.items():
        if len(names) > 1:
            problem("%s: the same family (family_sha256 %s) is stored as %s" % (CERT_LIST, f[:12], ", ".join(sorted(names))))
    # the other way: a row checked through a certificate has its certificate listed
    for r in rows:
        if r["tier"] in ("VERIFIED", "SCREENED") and r["verify_stamp"].startswith(CERT_STAMPS):
            if not any(cert_matches(c, r) for c in certs):
                problem("%s: %s row %s,%s,%s,%s is stamped by a certificate checker but has no certificate in %s"
                        % (TABLE, r["tier"], r["t"], r["v"], r["k"], r["N"], CERT_LIST))


def check_cphf_families(rows):
    """table/cphf_families/ (since 2026-12, CONVENTIONS.md section 7): covering perfect hash families read
    back from arrays the table stores. Every file is listed and every listing's file is there with its
    sha256; the family has the listed shape and family_sha256; its expansion rule gives the listed N and v;
    the relation is "rows" or "rows symbols a>b,..." (a renaming of all q symbols); the listing names a
    VERIFIED or SCREENED row with the same t, v, k, N and array_sha256 that has no certificate of its own;
    no family or array is listed twice. That the expansion has the array's rows is checked by
    tools/cphf/readback.py verify when a listing is made, not here (the arrays may be in a deposit)."""
    import hashlib
    if not os.path.isdir(CPHF_FAM):
        return
    if not os.path.exists(CPHF_FAM_LIST):
        problem("%s/ has no CPHF_FAMILIES.csv" % CPHF_FAM)
        return
    fams = list(csv.DictReader(open(CPHF_FAM_LIST, newline="", encoding="utf-8")))
    with open(CPHF_FAM_LIST, newline="", encoding="utf-8") as f:
        head = next(csv.reader(f), [])
    if head != CPHF_FAM_HEADER:
        problem("%s: header differs from %s" % (CPHF_FAM_LIST, ",".join(CPHF_FAM_HEADER)))
        return
    files = set(os.listdir(CPHF_FAM)) - {"CPHF_FAMILIES.csv"}
    listed = collections.Counter(c["file"] for c in fams)
    for f in sorted(files - set(listed)):
        problem("%s/%s is not listed in %s" % (CPHF_FAM, f, CPHF_FAM_LIST))
    for f, n in listed.items():
        if n > 1:
            problem("%s: %s is listed %d times" % (CPHF_FAM_LIST, f, n))
    certs = list(csv.DictReader(open(CERT_LIST, newline="", encoding="utf-8"))) if os.path.exists(CERT_LIST) else []
    seen_fam = {}
    seen_arr = collections.Counter(c["array_sha256"] for c in fams)
    for c in fams:
        where = "%s: %s" % (CPHF_FAM_LIST, c["file"])
        path = os.path.join(CPHF_FAM, c["file"])
        if not os.path.exists(path):
            problem("%s is listed but not in %s/" % (where, CPHF_FAM))
            continue
        if hashlib.sha256(open(path, "rb").read()).hexdigest() != c["sha256"]:
            problem("%s does not have the listed sha256" % where)
        if not HEX64.match(c["array_sha256"] or ""):
            problem("%s: array_sha256 is not 64 hex digits" % where)
        if seen_arr[c["array_sha256"]] > 1:
            problem("%s: its array is listed more than once" % where)
        m = re.match(r"^CPHF\((\d+); (\d+), (\d+), (\d+)\)$", c["family"])
        if not m:
            problem("%s: family %r not readable" % (where, c["family"][:40]))
            continue
        n, k, q, t = (int(x) for x in m.groups())
        if (str(k), str(t)) != (c["k"], c["t"]):
            problem("%s: family %s does not match k = %s, t = %s" % (where, c["family"], c["k"], c["t"]))
        try:
            fsha, fn, fk, _ = cphf_cert.family_identity(path, q, t)
            if (fn, fk) != (n, k):
                problem("%s is a %d x %d family, listed as %s" % (where, fn, fk, c["family"]))
            if fsha != c["family_sha256"]:
                problem("%s: family_sha256 is not the hash of its cphf1 serialization" % where)
            if fsha in seen_fam:
                problem("%s: the same family is listed as %s" % (where, seen_fam[fsha]))
            seen_fam[fsha] = c["file"]
            if c["expansion"] not in ("smc-1", "smc-1-affine"):
                problem("%s: expansion %r is not smc-1 or smc-1-affine" % (where, c["expansion"]))
            else:
                N, v = cphf_cert.expansion_runs(c["expansion"], n, q, t)
                if (str(N), str(v)) != (c["N"], c["v"]):
                    problem("%s: expansion %s gives N=%d, v=%d, listed N=%s, v=%s"
                            % (where, c["expansion"], N, v, c["N"], c["v"]))
        except (cphf_cert.CertError, OSError, UnicodeDecodeError) as e:
            problem("%s: %s" % (where, e))
        rel = c["relation"]
        if not CPHF_RELATION.match(rel):
            problem("%s: relation %r is not 'rows' or 'rows symbols a>b,...'" % (where, rel))
        elif rel != "rows":
            pairs = [tuple(int(x) for x in p.split(">")) for p in rel.split(" symbols ")[1].split(",")]
            if sorted(a for a, _ in pairs) != list(range(q)) or sorted(b for _, b in pairs) != list(range(q)):
                problem("%s: the symbol renaming is not a permutation of 0..%d" % (where, q - 1))
        match = [r for r in rows if r["tier"] in ("VERIFIED", "SCREENED")
                 and (r["t"], r["v"], r["k"], r["N"], r["array_sha256"]) == (c["t"], c["v"], c["k"], c["N"], c["array_sha256"])]
        if not match:
            problem("%s has no VERIFIED or SCREENED row with the same t, v, k, N and array_sha256" % where)
        elif any(cert_matches(x, r) for r in match for x in certs):
            problem("%s: its row already has a certificate in %s" % (where, CERT_LIST))


def cert_code_changed(base):
    """True when tools/construction_cert.py or ca_verify.c differs between git revision base and the working tree,
    or when that cannot be told. base is a revision of the repository whose table is checked. When that is not the
    repository of this code (the tests check a copy of the table in a repository of its own) base says nothing about
    the code, so it is not a change: until 2026-12-08 it counted as one, and the tests repeated every proof at every
    call."""
    if os.path.realpath(os.getcwd()) != os.path.realpath(CERT_REPO):
        return False
    try:
        r = subprocess.run(["git", "diff", "--quiet", base, "--"] + [os.path.join(CERT_REPO, f) for f in CERT_CODE],
                           cwd=CERT_REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return r.returncode != 0
    except OSError:
        return True


class CertBase:
    """What a construction certificate is rebuilt from, at git revision base: its line of CONSTRUCTIONS.csv, the
    files of its folder and the stored arrays it names. A certificate all of whose inputs are as they were at base
    rebuilds to what it rebuilt to there, so it is not rebuilt again (the nightly job rebuilds them all)."""

    def __init__(self, base, man):
        def git(*args):
            return subprocess.run(["git"] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  check=True).stdout.decode("utf-8")
        self.ok = False
        try:
            lst = list(csv.DictReader(git("show", "%s:%s" % (base, CONS_LIST)).splitlines()))
            old = list(csv.DictReader(git("show", "%s:%s" % (base, MANIFEST)).splitlines()))
            changed = git("diff", "--name-only", "-z", base, "--", CONS).split("\0")
        except (subprocess.CalledProcessError, OSError):
            return
        self.lines = {tuple(sorted(c.items())) for c in lst}
        self.arrays = {m["sha256"] for m in old} ^ {m["sha256"] for m in man}      # stored or removed since base
        self.folders = {os.path.dirname(f) for f in changed if f and os.path.relpath(f, CONS) != "CONSTRUCTIONS.csv"}
        self.ok = True

    def unchanged(self, c, path):
        if not self.ok or tuple(sorted(c.items())) not in self.lines:
            return False
        if c["construction"].startswith("roux"):      # its ingredients are rebuilt by what the frame says
            return False
        if os.path.dirname(path) in self.folders:
            return False
        with open(path, encoding="utf-8") as f:
            return not (set(re.findall(r"[0-9a-f]{64}", f.read())) & self.arrays)


def check_constructions(rows, man, full=False, since=None, part=None):
    """Construction certificates entered through a submission (constructions.csv, since 2026-11-02):
    every listing of table/constructions/CONSTRUCTIONS.csv names a certificate file there with the
    listed sha256, belongs to exactly one VERIFIED row with the same t, v, k, N and array_sha256
    whose stamp begins "construction_cert" (the listing's check begins with that stamp), names its
    stored array (if any) as MANIFEST lists it, and, up to CONS_RECHECK_ENTRIES entries, rebuilds
    (tools/construction_cert.py) to that array_sha256, unless since (a CertBase) says that nothing it is
    rebuilt from has changed, or it is not in the part (i, n) asked for (() for none); every VERIFIED row stamped construction_cert has a listing and no family_sha256. Files of the folder that no listing names (the maintainer's
    certificates of 2026-11-02) are allowed."""
    import hashlib
    stamped = [r for r in rows if r["tier"] == "VERIFIED" and r["verify_stamp"].startswith("construction_cert ")]
    if not os.path.exists(CONS_LIST):
        for r in stamped:
            problem("%s: row %s,%s,%s,%s is stamped construction_cert but %s does not exist"
                    % (TABLE, r["t"], r["v"], r["k"], r["N"], CONS_LIST))
        return 0
    raw = open(CONS_LIST, "rb").read()
    if b"\r" in raw:
        problem("%s: contains CR characters; the file is LF throughout" % CONS_LIST)
    lst = list(csv.DictReader(open(CONS_LIST, newline="", encoding="utf-8")))
    if raw.split(b"\n", 1)[0].decode("utf-8", "replace").replace('"', "").split(",") != CONS_HEADER:
        problem("%s: header differs from %s" % (CONS_LIST, ",".join(CONS_HEADER)))
        return 0
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import construction_cert
    mfile = {m["file"]: m["sha256"] for m in man}
    seen = collections.Counter((c["t"], c["v"], c["k"], c["N"], c["array_sha256"]) for c in lst)
    for number, c in enumerate(lst):
        key = (c["t"], c["v"], c["k"], c["N"], c["array_sha256"])
        name = "%s: %s" % (CONS_LIST, c["file"])
        if seen[key] > 1:
            problem("%s: the array %s is listed %d times" % (name, c["array_sha256"][:12], seen[key]))
        path = os.path.join(CONS, *c["file"].split("/"))
        if ".." in c["file"].split("/") or not os.path.isfile(path):
            problem("%s: the certificate is not in %s/" % (name, CONS))
            continue
        if hashlib.sha256(open(path, "rb").read()).hexdigest() != c["sha256"]:
            problem("%s: the certificate does not have the listed sha256" % name)
        if not HEX64.match(c["array_sha256"]):
            problem("%s: array_sha256 is not 64 hex digits" % name)
        match = [r for r in stamped if (r["t"], r["v"], r["k"], r["N"], r["array_sha256"]) == key]
        if len(match) != 1:
            problem("%s: %d VERIFIED rows stamped construction_cert have its t, v, k, N and array_sha256; one must"
                    % (name, len(match)))
        elif not c["check"].startswith(match[0]["verify_stamp"].split(" (")[0]):
            problem("%s: the check %r does not start with the row's stamp" % (name, c["check"][:40]))
        if c["stored"] and mfile.get(c["stored"]) != c["array_sha256"]:
            problem("%s: the stored array %s is not in %s with that sha256" % (name, c["stored"], MANIFEST))
        if int(c["N"]) * int(c["k"]) <= CONS_RECHECK_ENTRIES and not (since and since.unchanged(c, path)) \
                and (part is None or (part and number % part[1] == part[0])):
            try:
                res = construction_cert.run(path, table_dir=os.path.dirname(TABLE),
                                            skip=() if full else CONS_RECHECK_SKIP)
                if not res["ok"] or res["sha256"] != c["array_sha256"] or res["construction"] != c["construction"]:
                    problem("%s: tools/construction_cert.py does not rebuild the listed array (%s)"
                            % (name, "; ".join("[%s] %s" % f for f in res["failures"][:3]) or res["sha256"]))
            except construction_cert.CertError as e:
                problem("%s: the certificate is malformed (%s)" % (name, e))
    for r in stamped:
        if not any((c["t"], c["v"], c["k"], c["N"], c["array_sha256"]) == (r["t"], r["v"], r["k"], r["N"], r["array_sha256"])
                   for c in lst):
            problem("%s: row %s,%s,%s,%s is stamped construction_cert but has no listing in %s"
                    % (TABLE, r["t"], r["v"], r["k"], r["N"], CONS_LIST))
        if r.get("family_sha256") or not HEX64.match(r["array_sha256"]):
            problem("%s: row %s,%s,%s,%s stamped construction_cert must have an array_sha256 and no family_sha256"
                    % (TABLE, r["t"], r["v"], r["k"], r["N"]))
    return len(lst)


def check_arrays(rows, man):
    files = set(os.listdir(ARRAYS)) if os.path.isdir(ARRAYS) else set()
    mfiles = collections.Counter(m["file"] for m in man)
    for f, n in mfiles.items():
        if n > 1:
            problem("%s: file %s listed %d times" % (MANIFEST, f, n))
        if f not in files:
            problem("%s: %s is listed but not in %s/" % (MANIFEST, f, ARRAYS))
    for f in sorted(files - set(mfiles)):
        problem("%s/%s is not listed in %s" % (ARRAYS, f, MANIFEST))
    bysha = collections.defaultdict(list)
    for r in rows:
        if r["array_sha256"]:
            bysha[r["array_sha256"]].append(r)
    for m in man:
        match = [r for r in bysha.get(m["sha256"], [])
                 if r["tier"] in ("VERIFIED", "SCREENED")
                 and (r["t"], r["v"], r["k"], r["N"]) == (m["t"], m["v"], m["k"], m["N"])]
        if not match:
            problem("%s: %s (sha256 %s) has no VERIFIED or SCREENED table row with the same "
                    "t, v, k, N" % (MANIFEST, m["file"], m["sha256"][:12]))
        sae = m.get("status_at_entry")
        if sae not in ("equals_best", "exceeds_snapshot", "above_snapshot", "above_best", "screened"):
            problem("%s: %s has unknown status_at_entry %r" % (MANIFEST, m["file"], sae))
        if m.get("status") != sae:
            problem("%s: %s has status_at_entry %r but status %r; the older column status repeats it"
                    % (MANIFEST, m["file"], sae, m.get("status")))
        if sae == "screened" and any(r["tier"] == "VERIFIED" for r in match):
            problem("%s: %s has status_at_entry screened but a VERIFIED row; it follows the exact check"
                    % (MANIFEST, m["file"]))


def _stairs(points):
    """{(t,v): (sorted ks, suffix minima)} from {(t,v,k): N}"""
    by = collections.defaultdict(dict)
    for (t, v, k), n in points.items():
        by[(t, v)][k] = min(n, by[(t, v)].get(k, n))
    out = {}
    for tv, d in by.items():
        ks = sorted(d); suf = [0] * len(ks); m = 10 ** 30
        for i in range(len(ks) - 1, -1, -1):
            m = min(m, d[ks[i]]); suf[i] = m
        out[tv] = (ks, suf)
    return out


def _look(st, t, k, v):
    if t <= 0: return 1
    if t == 1: return v
    if k < t: return 0
    if k == t: return v ** t
    if (t, v) not in st: return None
    ks, suf = st[(t, v)]
    i = bisect.bisect_left(ks, k)
    return suf[i] if i < len(ks) else None


def check_derived(rows):
    """table/derived.csv (tools/derive_table.py), checked without the engine: every line is
    below the counted lookup (or, past the table's range, has none and says so), names a published construction, and its arithmetic, with every
    ingredient equal to the lookup (counted or derived) at that point, gives its N."""
    if not os.path.exists(DERIVED):
        return 0
    der = list(csv.DictReader(open(DERIVED, newline="", encoding="utf-8")))
    if der and list(der[0].keys()) != DERIVED_HEADER:
        problem("%s: header differs from %s" % (DERIVED, ",".join(DERIVED_HEADER)))
        return 0
    cnt = {}
    for r in counted(rows):
        key = (int(r["t"]), int(r["v"]), int(r["k"])); n = int(float(r["N"]))
        cnt[key] = min(n, cnt.get(key, n))
    st0 = _stairs(cnt)
    comb = dict(cnt)
    for d in der:
        key = (int(d["t"]), int(d["v"]), int(d["k"])); n = int(d["N"])
        comb[key] = min(n, comb.get(key, n))
    st1 = _stairs(comb)
    tok = re.compile(r"(?<!D)CAN\((\d+),(\d+),(\d+)\)=(\d+)")   # not the DCAN of k-ary Roux
    for d in der:
        t, v, k, n = int(d["t"]), int(d["v"]), int(d["k"]), int(d["N"])
        where = "%s: %d,%d,%d,%d" % (DERIVED, t, v, k, n)
        if d["law"] not in DERIVED_LAWS:
            problem("%s: unknown construction %r" % (where, d["law"])); continue
        l0 = _look(st0, t, k, v)
        if d["lookup_N"] == "" or d["gain_pct"] == "":
            # past the table's range (derive_table.py EXT_LADDER): no counted value at this k
            if l0 is not None or d["lookup_N"] != "" or d["gain_pct"] != "":
                problem("%s: lookup left empty but the counted lookup is %s" % (where, l0)); continue
        elif l0 is None or n >= l0 or int(d["lookup_N"]) != l0:
            problem("%s: not below the counted lookup %s (line says %s)" % (where, l0, d["lookup_N"])); continue
        expr = d["arithmetic"]
        bad = []
        def sub(m):
            tt, kk, vv, x = (int(g) for g in m.groups())
            if _look(st1, tt, kk, vv) != x:
                bad.append("CAN(%d,%d,%d)=%d but the lookup is %s" % (tt, kk, vv, x, _look(st1, tt, kk, vv)))
            return str(x)
        expr = tok.sub(sub, expr)
        if bad:
            problem("%s: %s" % (where, "; ".join(bad))); continue
        expr = re.sub(r", q=\d+, e=\d+, p=\d+$", "", expr)              # PCT parameters
        expr = re.sub(r"^M=(\d+) x", r"\1 x", expr)                     # PCT copies
        expr = re.sub(r"DCAN\(2,\d+,\d+\)=(\d+) \(Yin 2003, .*\)$", r"\1", expr)   # group names may hold parentheses
        expr = re.sub(r"2q\^2-q=(\d+)", r"\1", expr)                    # Shokri-Moura cap
        expr = re.sub(r"C\((\d+)\+1,2\)", lambda m: str(math.comb(int(m.group(1)) + 1, 2)), expr)
        expr = re.sub(r"^floor\((.*) / (\d+)\)$", r"(\1)//(\2)", expr)
        expr = expr.replace("x", "*").replace("^", "**")
        if not re.fullmatch(r"[0-9+\-*/() ,min]*", expr):
            problem("%s: arithmetic not understood: %s" % (where, d["arithmetic"])); continue
        try:
            val = eval(expr, {"__builtins__": {}}, {"min": min})
        except Exception as e:  # noqa: BLE001
            problem("%s: arithmetic %r failed: %s" % (where, d["arithmetic"], e)); continue
        if val != n:
            problem("%s: arithmetic gives %s" % (where, val))
    return len(der)


def check_guarantee(rows, warn=False, old_count=None):
    """CONVENTIONS.md section 4: no SCREENED, FAILED_PENDING_RECHECK or DISPUTED row has an N below the
    counted best (the Colbourn rule) at its point, so a program that takes the smallest N over all rows
    whatever their tier gets the counted value. A row past every counted row of its t and v (no counted
    best at its point) is also reported, since such a program would take its N. With warn, a break is
    printed as a GitHub ::warning:: line, not a problem. With old_count (the number of rows at the base of a
    pull request), a break by a row that was already there is a warning too, so an unrelated pull request is
    not failed by a SCREENED row on main waiting for its exact check; a row the pull request adds is a problem.
    Returns (rows checked, rows that break it)."""
    st = collections.defaultdict(list)
    for r in counted(rows):
        st[(r["t"], r["v"])].append((int(r["k"]), int(float(r["N"]))))
    n = bad = 0
    for pos, r in enumerate(rows):
        if r["tier"] not in ("SCREENED", "FAILED_PENDING_RECHECK", "DISPUTED"):
            continue
        n += 1
        b = stair_min(st[(r["t"], r["v"])], int(r["k"]))
        if b is None or int(float(r["N"])) < b:
            bad += 1
            soft = warn or (old_count is not None and pos < old_count)
            (warning if soft else problem)("%s: %s row %s,%s,%s,%s is below the counted best at its point (%s); CONVENTIONS.md "
                    "section 4 promises it is not" % (TABLE, r["tier"], r["t"], r["v"], r["k"], r["N"],
                                                      "none" if b is None else b))
    return n, bad


def warning(msg):
    print("::warning::" + msg)


ABOVE_RULE = "table/above_rule_rows.csv"
ABOVE_RULE_HEADER = ["id", "reason", "decided_by", "date"]


def above_rule_rows(rows, table_dir=os.path.dirname(FRAME)):
    """the counted rows past the baseline's column range of their t and v that set a new counted value (no other
    counted row at k' >= k has N or less) while a line of derived.csv at the same t and v and a width k' >= k is
    smaller: [(position, id, (N, k', law))] (CONVENTIONS.md section 6, version 1.4)"""
    ids = build_frame.row_ids(rows)
    cnt = counted(rows)
    cpos = {id(r) for r in cnt}
    bk = build_frame.baseline_kmax(rows)
    floor = build_frame.derived_floor(table_dir)
    pts = collections.defaultdict(list)
    for r in cnt:
        pts[(int(r["t"]), int(r["v"]))].append((int(r["k"]), int(r["N"]), id(r)))
    out = []
    for pos, r in enumerate(rows):
        if id(r) not in cpos:
            continue
        t, v, k, n = int(r["t"]), int(r["v"]), int(r["k"]), int(r["N"])
        if k <= bk[(t, v)] or build_frame.above_rule(floor, t, v, k, n) is None:
            continue
        if any(k2 >= k and n2 <= n and x != id(r) for k2, n2, x in pts[(t, v)]):
            continue                                  # not a new counted value: the frame does not show it
        out.append((pos, ids[pos], build_frame.derived_witness(table_dir, t, v, k)))
    return out


def check_above_rule(rows, old_count, table_dir=os.path.dirname(FRAME)):
    """CONVENTIONS.md section 6 (version 1.4): every counted row past the baseline's column range that sets a new
    counted value above a line of derived.csv at a width k' >= k is a ::warning:: for the maintainer, never a
    problem, unless table/above_rule_rows.csv lists its id (accepted knowingly). It is checked on every run, so a
    row that a regenerated derived.csv comes to beat is reported too; a row added since the base (position
    old_count or later) is named as added. The list itself is checked: its header, one line per id, every id a row
    of the table. Returns (rows reported, rows allowed by the list)."""
    path = os.path.join(table_dir, os.path.basename(ABOVE_RULE))
    allowed = {}
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            rd = csv.DictReader(f)
            if rd.fieldnames != ABOVE_RULE_HEADER:
                problem("%s: header must be %s" % (ABOVE_RULE, ",".join(ABOVE_RULE_HEADER)))
            known = set(build_frame.row_ids(rows))
            for i, a in enumerate(rd, 2):
                rid = (a.get("id") or "").strip()
                if rid not in known:
                    problem("%s line %d: %r is not the id of a row of %s" % (ABOVE_RULE, i, rid, TABLE))
                elif rid in allowed:
                    problem("%s line %d: %s is listed twice" % (ABOVE_RULE, i, rid))
                if not (a.get("reason") or "").strip() or not (a.get("decided_by") or "").strip() \
                        or not DATE.match(a.get("date") or ""):
                    problem("%s line %d: reason, decided_by and a date YYYY-MM-DD are required" % (ABOVE_RULE, i))
                allowed[rid] = a
    n = ok = 0
    for pos, rid, w in above_rule_rows(rows, table_dir):
        if rid in allowed:
            ok += 1
            continue
        n += 1
        r = rows[pos]
        added = old_count is not None and pos >= old_count
        warning("%s: %s %s, CA(%s; %s, %s, %s), is above a published size rule: %s vs %s value %d at k' = %d "
                "(%s); it counts, but does not widen the counted range of the frame (CONVENTIONS.md section 6). "
                "The maintainer decides: accept it knowingly with a line in %s"
                % (TABLE, "added row" if added else "row", rid, r["N"], r["t"], r["k"], r["v"], r["N"], w[2], w[0], w[1], DERIVED, ABOVE_RULE))
    return n, ok


def check_frame_veto(rows, warn=False, table_dir=os.path.dirname(FRAME)):
    """CONVENTIONS.md section 6 (versions 1.3 and 1.4): past the counted range of its t and v (its widest counted row,
    less a row past the baseline's range that derived.csv beats at its own width), a derived line of the
    committed frame has no line of the committed derived.csv at the same t and v and a width k' >= k, by any size
    rule counted or not, with a smaller N. With warn (the table-page workflow, after merge) a break is a GitHub
    ::warning:: line, not a problem, like the section 4 guarantee. Returns (lines checked, lines that break it)."""
    frame = os.path.join(table_dir, "ca_frame.csv")
    derived = os.path.join(table_dir, "derived.csv")
    if not os.path.exists(frame):
        return 0, 0
    floor = build_frame.derived_floor(table_dir)
    kmax, _ = build_frame.counted_range(rows, counted(rows), floor)     # the counted range, as the frame has it
    n = bad = 0
    for d in csv.DictReader(open(frame, newline="", encoding="utf-8")):
        if d.get("basis") != "derived" or not all((d.get(c) or "").isdigit() for c in ("t", "v", "k", "N")):
            continue
        tv, k, size = (int(d["t"]), int(d["v"])), int(d["k"]), int(d["N"])
        if k <= kmax[tv]:
            continue
        n += 1
        low = build_frame.floor_at(floor, tv, k)
        if low < size:
            bad += 1
            (warning if warn else problem)(
                "%s: derived line %d,%d,%d,%d is past the counted range of its t and v, but %s has %d at a width "
                "k' >= k; CONVENTIONS.md section 6 withholds it (run python3 tools/derive_table.py, then "
                "python3 tools/build_frame.py)" % (frame, tv[0], tv[1], k, size, derived, low))
    return n, bad


def _fd_min(n, t, v, k, nd, nf):
    """the smallest size reached from a row (t, v, k, N = n) by nd derive and nf fuse steps in any order (the
    closure under fuse and derive keeps the smallest), or None when no order is allowed (derive needs k - 1 > t
    after the step)"""
    # best[(a, b)]: the smallest size after a derive and b fuse steps
    best = {(0, 0): n}
    for a in range(nd + 1):
        for b in range(nf + 1):
            if (a, b) == (0, 0):
                continue
            tc, vc, kc = t - a, v - b, k - a
            c = []
            if a > 0 and (a - 1, b) in best and kc > tc:
                c.append(best[(a - 1, b)] // vc)                  # derive from strength tc + 1 at width kc + 1
            if b > 0 and (a, b - 1) in best:
                c.append(best[(a, b - 1)] - 2)                    # fuse from vc + 1 symbols
            if c:
                best[(a, b)] = min(c)
    return best.get((nd, nf))


def frame_workings_ok(d, ids):
    """a derived frame line: each working of constructions_all is the construction label of the source row named
    first at the same place in ids_all, then its steps: ':fuse' (one symbol), ':derive' (one strength, one column
    less) and ':add1' (one column more, CKRS 2010 Theorem 3.2, t >= 3), v of the source - v fuse steps, t of the
    source - t derive steps and k - k of the source + (t of the source - t) add1 steps; no label ends in one of
    them, so the steps split off unambiguously. Each add1 step at t >= 4 names its ingredient row after a '+' in
    ids_all, in step order; an add1 step at t = 3 names none (its ingredient is the trivial CA(v; 1, k - 1, v), v
    constant rows, so it adds v(v-1)v). Walking the steps from the source row's N (fuse: - 2; derive: floor division by v; add1: + v(v-1)
    times the ingredient, which is the ingredient row fused and derived to strength t - 2 and the step's v, the
    smallest over the orders, at a width of at least k - 1 before the step) gives the line's N; the line's tier is
    CITED when a row of its first working is CITED, else VERIFIED, and its entered date is the latest of them."""
    works = d["constructions_all"].split(build_frame.ALL_SEP)
    srcs = d["ids_all"].split(";")
    if len(works) != len(srcs) or not works or d["construction"] != works[0]:
        return False
    t, v, k, N = int(d["t"]), int(d["v"]), int(d["k"]), int(d["N"])
    for wi, (w, spec) in enumerate(zip(works, srcs)):
        named = spec.split("+")
        if any(x not in ids for x in named):
            return False
        r = ids[named[0]]
        ings = [ids[x] for x in named[1:]]
        nd, nf = int(r["t"]) - t, int(r["v"]) - v
        na = k - int(r["k"]) + nd
        if nd < 0 or nf < 0 or na < len(ings) or nd + nf + na == 0:
            return False
        parts = w.rsplit(":", nd + nf + na)
        label = build_frame.frame_label(r, named[0])
        steps = parts[1:]
        if len(parts) != nd + nf + na + 1 or parts[0] != label or re.search(r":(fuse|derive|add1)$", label) \
                or steps.count("fuse") != nf or steps.count("derive") != nd or steps.count("add1") != na:
            return False
        tc, vc, kc, n = int(r["t"]), int(r["v"]), int(r["k"]), int(r["N"])
        it = iter(ings)
        for s in steps:
            if s == "fuse":
                vc, n = vc - 1, n - 2
            elif s == "derive":
                if kc - 1 <= tc - 1:
                    return False
                tc, kc, n = tc - 1, kc - 1, n // vc
            elif tc == 3:
                if kc <= tc:
                    return False
                kc, n = kc + 1, n + vc * (vc - 1) * vc                # the trivial CA(v; 1, k - 1, v), no row
            else:
                g = next(it, None)
                if g is None:
                    return False
                gt, gv, gk = int(g["t"]), int(g["v"]), int(g["k"])
                if tc < build_frame.ADD1_TMIN or gt < tc - 2 or gv < vc or gk - (gt - (tc - 2)) < kc - 1 or kc <= tc:
                    return False
                b = _fd_min(int(g["N"]), gt, gv, gk, gt - (tc - 2), gv - vc)
                if b is None:
                    return False
                kc, n = kc + 1, n + vc * (vc - 1) * b
        if next(it, None) is not None or (tc, vc, kc, n) != (t, v, k, N):
            return False
        if wi == 0:
            head = [r] + ings
            tier = "CITED" if any(x["tier"] == "CITED" for x in head) else "VERIFIED"
            if d["tier"] != tier or d["entered"] != max(x.get("entered") or "" for x in head):
                return False
    return True


def check_frame(rows, pr):
    """table/ca_frame.csv (tools/build_frame.py): the header of CONVENTIONS.md section 7, closed lists,
    ids of the fixed grammar naming rows of the table at the line's point and size, and (except on a
    pull request, where it is regenerated after merge, like the counts) equal to a fresh build;
    table/ca_table.csv.gz decompresses to table/ca_table.csv."""
    if not os.path.exists(FRAME):
        if not pr:
            problem("%s is missing; run python3 tools/build_frame.py" % FRAME)
        return 0
    raw = open(FRAME, "rb").read()
    if b"\r" in raw:
        problem("%s: contains CR characters; the file is LF throughout" % FRAME)
    fr = list(csv.reader(open(FRAME, newline="", encoding="utf-8")))
    if not fr or fr[0] != build_frame.FRAME_HEADER:
        problem("%s: header differs from %s" % (FRAME, ",".join(build_frame.FRAME_HEADER)))
        return 0
    ids = dict(zip(build_frame.row_ids(rows), rows))
    cnt = {id(r) for r in counted(rows)}
    for n, line in enumerate(fr[1:], 2):
        if len(line) != len(build_frame.FRAME_HEADER):
            problem("%s line %d: %d fields" % (FRAME, n, len(line))); continue
        d = dict(zip(build_frame.FRAME_HEADER, line))
        where = "%s line %d" % (FRAME, n)
        if not all(d[c].isdigit() for c in ("t", "v", "k", "N")):
            problem("%s: t, v, k, N are not integers" % where); continue
        if d["basis"] not in build_frame.BASIS_VALUES or d["tier"] not in ("CITED", "VERIFIED") \
                or d["get"] not in build_frame.GET_VALUES \
                or d["constant_rows_basis"] not in build_frame.CR_BASIS_VALUES + ("",) \
                or (d["constant_rows"] and not d["constant_rows"].isdigit()):
            problem("%s: a value outside its closed list" % where); continue
        for c in ("id", "prev_id"):
            if d[c] and (not build_frame.ID_RE.match(d[c]) or d[c] not in ids):
                problem("%s: %s %r names no row of the table" % (where, c, d[c]))
        for c in re.split(r"[;+]", d["ids_all"]):
            if not build_frame.ID_RE.match(c) or c not in ids:
                problem("%s: ids_all names %r, no row of the table" % (where, c))
        if d["basis"] == "row" and d["first_reached"] not in ids:
            problem("%s: first_reached %r names no row of the table" % (where, d["first_reached"]))
        if d["basis"] == "derived" and d["first_reached"]:
            problem("%s: a derived line has a first_reached" % where)
        if d["basis"] == "row":
            r = ids.get(d["id"])
            if r is None or id(r) not in cnt or (r["t"], r["v"], r["k"], r["N"], r["tier"]) != \
                    (d["t"], d["v"], d["k"], d["N"], d["tier"]):
                problem("%s: the row %s is not a counted row with this t, v, k, N and tier" % (where, d["id"]))
        elif d["id"] or d["get"] != "none" or not frame_workings_ok(d, ids):
            problem("%s: a derived line has an id, an array, or a working that is not its source row's label "
                    "followed by one ':fuse' per symbol, one ':derive' per strength it lowers and one ':add1' per "
                    "column it adds, with an ingredient row per add1 step, that gives its N, tier and entry date"
                    % where)
    if not pr:
        lines, _, _ = build_frame.build(os.path.dirname(TABLE))
        if raw.decode("utf-8") != build_frame.frame_text(lines):
            problem("%s differs from a fresh build; run python3 tools/build_frame.py" % FRAME)
        try:
            import gzip
            same = gzip.decompress(open(TABLE_GZ, "rb").read()) == open(TABLE, "rb").read()
        except (OSError, EOFError):
            same = False
        if not same:
            problem("%s does not decompress to %s; run python3 tools/build_frame.py" % (TABLE_GZ, TABLE))
    return len(fr) - 1


def check_external(rows, man):
    """table/EXTERNAL.csv: arrays kept in a public deposit (tools/external_array.py)."""
    if not os.path.exists(EXTERNAL):
        return
    raw = open(EXTERNAL, "rb").read()
    if b"\r" in raw:
        problem("%s: contains CR characters; the file is LF throughout" % EXTERNAL)
    ext = list(csv.DictReader(open(EXTERNAL, newline="", encoding="utf-8")))
    hdr = raw.split(b"\n", 1)[0].decode("utf-8", "replace").split(",")
    if hdr != EXTERNAL_HEADER:
        problem("%s: header differs from %s" % (EXTERNAL, ",".join(EXTERNAL_HEADER)))
        return
    msha = {m["sha256"] for m in man}
    bysha = collections.defaultdict(list)
    for r in rows:
        if r["array_sha256"]:
            bysha[r["array_sha256"]].append(r)
    seen = collections.Counter(e["sha256"] for e in ext)
    for e in ext:
        sha = e["sha256"]
        if not HEX64.match(sha):
            problem("%s: sha256 %r is not 64 lower-case hex digits" % (EXTERNAL, sha))
            continue
        if seen[sha] > 1:
            problem("%s: sha256 %s listed %d times" % (EXTERNAL, sha[:12], seen[sha]))
        if sha in msha:
            problem("%s: %s is also in %s; an array is either in the repository or external"
                    % (EXTERNAL, sha[:12], MANIFEST))
        match = [r for r in bysha.get(sha, []) if r["tier"] in ("VERIFIED", "SCREENED")
                 and (r["t"], r["v"], r["k"], r["N"]) == (e["t"], e["v"], e["k"], e["N"])]
        if not match:
            problem("%s: %s has no VERIFIED or SCREENED table row with the same t, v, k, N"
                    % (EXTERNAL, sha[:12]))
        elif any(r["tier"] == "VERIFIED" for r in match) != (e["status"] == "verified"):
            # "verified" once a VERIFIED row has the hash (also a VERIFIED row added beside the
            # SCREENED one by an upgrade request, tools/check_upgrades.py), "screened" before
            problem("%s: %s status %s does not match the tiers of its table rows"
                    % (EXTERNAL, sha[:12], e["status"]))
        if e["status"] not in ("verified", "screened"):
            problem("%s: %s has unknown status %r" % (EXTERNAL, sha[:12], e["status"]))
        base = e["location"].split("::", 1)[0]
        mm = re.match(r"^https://([A-Za-z0-9.-]+)/\S+$", base)
        if not mm or not any(mm.group(1).lower() == h or mm.group(1).lower().endswith("." + h)
                             for h in EXTERNAL_HOSTS):
            problem("%s: %s location %r is not an https URL on %s"
                    % (EXTERNAL, sha[:12], e["location"], ", ".join(EXTERNAL_HOSTS)))


CONSTANT_ROWS = "table/constant_rows.csv"
CONSTANT_ROWS_HEADER = ["array_sha256", "constant_rows", "basis", "witness_rows", "method", "computed"]


def check_constant_rows(rows, man):
    """table/constant_rows.csv (tools/constant_rows_table.py): one line per array, the hash of a VERIFIED
    row, 1 <= count <= v, basis exact or lower_bound, as many distinct witness rows as the count, each
    within the array's N; not for an array whose MANIFEST line already has a count."""
    if not os.path.exists(CONSTANT_ROWS):
        return
    raw = open(CONSTANT_ROWS, "rb").read()
    if b"\r" in raw:
        problem("%s: contains CR characters; the file is LF throughout" % CONSTANT_ROWS)
    hdr = raw.split(b"\n", 1)[0].decode("utf-8", "replace").split(",")
    if hdr != CONSTANT_ROWS_HEADER:
        problem("%s: header differs from %s" % (CONSTANT_ROWS, ",".join(CONSTANT_ROWS_HEADER)))
        return
    recs = list(csv.DictReader(open(CONSTANT_ROWS, newline="", encoding="utf-8")))
    ver = {}
    for r in rows:
        if r["tier"] == "VERIFIED" and r["array_sha256"]:
            ver.setdefault(r["array_sha256"], r)
    counted = {m["sha256"] for m in man if (m.get("constant_rows") or "").isdigit()}
    seen = collections.Counter(c["array_sha256"] for c in recs)
    for c in recs:
        sha = c["array_sha256"]
        if not HEX64.match(sha):
            problem("%s: sha256 %r is not 64 lower-case hex digits" % (CONSTANT_ROWS, sha))
            continue
        if seen[sha] > 1:
            problem("%s: %s listed %d times" % (CONSTANT_ROWS, sha[:12], seen[sha]))
        if sha in counted:
            problem("%s: %s already has its count in %s" % (CONSTANT_ROWS, sha[:12], MANIFEST))
        r = ver.get(sha)
        if r is None:
            problem("%s: %s is the array of no VERIFIED row" % (CONSTANT_ROWS, sha[:12]))
            continue
        n = c["constant_rows"]
        if not n.isdigit() or not 1 <= int(n) <= int(r["v"]):
            problem("%s: %s count %r is not between 1 and v = %s" % (CONSTANT_ROWS, sha[:12], n, r["v"]))
            continue
        if c["basis"] not in ("exact", "lower_bound"):
            problem("%s: %s basis %r is not exact or lower_bound" % (CONSTANT_ROWS, sha[:12], c["basis"]))
        wit = c["witness_rows"].split()
        if (len(wit) != int(n) or len(set(wit)) != len(wit)
                or not all(w.isdigit() and 1 <= int(w) <= int(r["N"]) for w in wit)):
            problem("%s: %s witness_rows is not %s distinct rows between 1 and N = %s"
                    % (CONSTANT_ROWS, sha[:12], n, r["N"]))
        if not c["method"] or not re.match(r"^\d{4}-\d{2}-\d{2}$", c["computed"]):
            problem("%s: %s needs a method and a computed date (YYYY-MM-DD)" % (CONSTANT_ROWS, sha[:12]))


LINK = re.compile(r"\]\(([^)\s]+)\)")
CODE = re.compile(r"`([^`\s]+)`")
PATHLIKE = re.compile(r"^(\.\./|\./)?([A-Za-z0-9_.-]+/)+[A-Za-z0-9_.*-]+(\.[A-Za-z0-9]+)?/?$")
TOPDIRS = ("table/", "tools/", "submissions/", "results/", "r/", "docs/", ".github/", "../")


def tracked_markdown():
    try:
        out = subprocess.run(["git", "ls-files", "*.md"], capture_output=True, text=True, check=True).stdout
        return [p for p in out.split("\n") if p]
    except Exception:
        found = []
        for d, _, fs in os.walk("."):
            if "/.git" in d:
                continue
            found += [os.path.join(d, f)[2:] for f in fs if f.endswith(".md")]
        return found


def resolves(doc, ref):
    ref = ref.split("#", 1)[0].rstrip("/")
    if not ref:
        return True
    # relative to the document's folder or to any folder above it, up to the root
    base = os.path.dirname(doc)
    while True:
        cand = os.path.normpath(os.path.join(base, ref))
        if any(ch in cand for ch in "*<>") or os.path.exists(cand):
            return True
        if not base:
            return False
        base = os.path.dirname(base)


PLAIN = re.compile(r"(?<![\w/.`-])((?:\.\./)?(?:table|tools|submissions|results|r|docs)/[A-Za-z0-9_./-]*[A-Za-z0-9_-]\.(?:md|csv|py|R|c|txt|yml|rda|html)(?:\.gz)?)(?![\w/])")


# A submission's HOW.md can name files of two repositories: ca-tools (a starting array, a ca-tools tool
# in the recipe) and the contributor's own (their program and data, after its link). ca-tools never
# runs or reads the contributor's files, so a missing path there is not ours to report. Paths under
# table/, submissions/ and ../ can only mean ca-tools and are always checked. Any other missing path
# in a submission folder is reported only if ca-tools has had that file at some time, so a renamed or
# removed ca-tools tool is still caught. Without full history (a shallow clone) every missing path
# is reported, as before.
ALWAYS_OURS = ("table/", "submissions/", "../")
MAYBE_THEIRS = tuple(d for d in TOPDIRS if d not in ALWAYS_OURS)
_history = {}


def _full_history():
    if "shallow" not in _history:
        try:
            out = subprocess.run(["git", "rev-parse", "--is-shallow-repository"], capture_output=True,
                                 text=True, check=True).stdout.strip()
            _history["shallow"] = out != "false"
        except Exception:
            _history["shallow"] = True
    return not _history["shallow"]


def ever_in_ca_tools(path):
    """True if ca-tools has had this file at some time (or if that cannot be told)."""
    if not _full_history():
        return True
    if path not in _history:
        try:
            out = subprocess.run(["git", "rev-list", "-1", "HEAD", "--", path], capture_output=True,
                                 text=True, check=True).stdout.strip()
            _history[path] = bool(out)
        except Exception:
            _history[path] = True
    return _history[path]


def report_missing(doc, ref):
    """Whether a path that does not resolve is a problem (see the note above ALWAYS_OURS)."""
    ref = ref.split("#", 1)[0].rstrip("/")
    if not doc.startswith("submissions/") or not ref.startswith(MAYBE_THEIRS):
        return True
    base = os.path.dirname(doc)
    while True:
        cand = os.path.normpath(os.path.join(base, ref))
        if not cand.startswith("..") and ever_in_ca_tools(cand):
            return True
        if not base:
            return False
        base = os.path.dirname(base)


TABLE_ARRAY = re.compile(r"^CA_\d+_\d+_\d+_\d+(_[0-9a-f]+)?\.txt(\.gz)?$")


def placeholder(ref):
    """A missing path under table/arrays/ whose name is not a table file name (CA_N_t_k_v.txt) is a
    placeholder in a recipe, such as table/arrays/START.txt, not a reference to a file."""
    ref = ref.split("#", 1)[0].rstrip("/")
    if not ref.startswith("table/arrays/"):
        return False
    name = ref[len("table/arrays/"):]
    return bool(name) and "/" not in name and not TABLE_ARRAY.match(name)


def gz_hint(doc, ref):
    """For a path that does not exist but whose .gz does (arrays over 1 MiB are stored gzipped in
    table/arrays), the fix to add to the message."""
    ref = ref.split("#", 1)[0].rstrip("/")
    if ref.endswith(".txt") and resolves(doc, ref + ".gz"):
        name = ref.rsplit("/", 1)[-1]
        return ("; it is stored compressed as %s.gz (arrays over 1 MiB are kept gzipped), so name that "
                "file and add `gunzip -c %s.gz > %s` to the recipe first" % (name, ref, name))
    return ""


def check_links():
    for doc in tracked_markdown():
        if os.path.basename(doc) == "NOT_APPLIED.md":
            # the table workflow's own report on a submission it did not enter: it names the array files that
            # would have been stored (2026-12-08: such a report made every later run of the table workflow fail)
            continue
        text = open(doc, encoding="utf-8").read()
        for m in LINK.finditer(text):
            ref = m.group(1)
            if re.match(r"^[a-z]+:", ref) or ref.startswith("#"):
                continue
            if not resolves(doc, ref) and report_missing(doc, ref) and not placeholder(ref):
                problem("%s: link to %s, which does not exist%s" % (doc, ref, gz_hint(doc, ref)))
        for m in CODE.finditer(text):
            ref = m.group(1)
            if not PATHLIKE.match(ref) or not ref.startswith(TOPDIRS):
                continue
            if "<" in ref or "*" in ref:
                continue
            if not resolves(doc, ref) and report_missing(doc, ref) and not placeholder(ref):
                problem("%s: names `%s`, which does not exist%s" % (doc, ref, gz_hint(doc, ref)))
        for m in PLAIN.finditer(text):
            ref = m.group(1)
            if not resolves(doc, ref) and report_missing(doc, ref) and not placeholder(ref):
                problem("%s: names %s, which does not exist%s" % (doc, ref, gz_hint(doc, ref)))


def main():
    args = sys.argv[1:]
    raw, rows, man = load()
    c = counts(rows, man)
    text = open(README, encoding="utf-8").read()
    blk, i, j = current_block(text)
    if "--write" in args:
        if blk is None:
            sys.exit("%s has no generated block (%s ... %s)" % (README, BEGIN, END))
        new = text[:i] + block(c) + text[j:]
        if new != text:
            open(README, "w", encoding="utf-8").write(new)
            print("%s: generated counts updated" % README)
        else:
            print("%s: generated counts already current" % README)
        return 0
    if "--check" not in args:
        print(__doc__)
        return 2
    check_structure(raw, rows, man)
    check_arrays(rows, man)
    check_external(rows, man)
    check_constant_rows(rows, man)
    for p in priority.check_file(os.path.dirname(TABLE)) + priority.unmatched(rows, os.path.dirname(TABLE)):
        problem(p)
    nder = check_derived(rows)
    nframe = check_frame(rows, "--pr" in args)
    old_count = base_row_count(args[args.index("--base") + 1]) \
        if "--base" in args and args.index("--base") + 1 < len(args) else None
    nguar, nbad = check_guarantee(rows, "--guarantee-warn" in args, old_count)
    check_frame_veto(rows, "--guarantee-warn" in args)
    nabove, _ = check_above_rule(rows, old_count)
    check_certificates(rows)
    check_cphf_families(rows)
    base = args[args.index("--base") + 1] if "--base" in args and args.index("--base") + 1 < len(args) else None
    everything = "--full-certificates" in args
    part = None
    if everything:
        m = re.match(r"^(\d+)/(\d+)$", (args[args.index("--full-certificates") + 1:] or [""])[0])
        if not m or int(m.group(1)) >= int(m.group(2)):
            sys.exit("--full-certificates needs I/N with I from 0 to N-1")
        part = (int(m.group(1)), int(m.group(2)))
    code = bool(base) and cert_code_changed(base)
    check_constructions(rows, man, full=everything or code,
                        since=CertBase(base, man) if base and not code and not everything else None,
                        part=() if "--no-proofs" in args else part)
    check_builds_on(rows)
    check_lower_bounds(rows)
    check_disputed(rows, man)
    check_retracted(rows)
    check_source_checks()
    check_upgrades(rows)
    for p in correct_credit.check_log(rows, os.path.dirname(TABLE)):
        problem(p)
    store, shared = check_sizes()
    check_links()
    if "--base" in args:
        i = args.index("--base")
        if i + 1 >= len(args) or not args[i + 1]:
            problem("--base needs a git revision")
        else:
            added = check_append_only(args[i + 1])
            print("append-only against %s: %d rows added" % (args[i + 1], added))
    if c["worse"]:
        problem("the CITED and VERIFIED lookups are worse than the frozen tables at %d points" % c["worse"])
    if "--pr" not in args:
        if blk is None:
            problem("%s: generated counts block missing" % README)
        elif blk != block(c):
            problem("%s: generated counts are out of date; run python3 tools/consistency.py --write"
                    % README)
    for p in problems:
        print("PROBLEM  " + p)
    print("consistency: %d rows, %d arrays, %.0f MB stored (and %.0f MB shared with submissions), %d derived points, %d frame steps, "
          "%d uncounted rows not below the counted best, %d unlisted rows above a size rule, %d problems"
          % (c["rows"], c["arrays"], store / 1e6, shared / 1e6, nder, nframe, nguar - nbad, nabove,
             len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
