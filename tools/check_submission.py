#!/usr/bin/env python3
"""check_submission - verify a covering array submission against the table.

A submission is a directory submissions/<slug>/ holding claims.csv
(header t,v,k,N,file,source_detail,construction,builds_on,credit,notes)
and the array files it names. For every claim this script parses the array, checks its shape
and symbols, canonicalizes it exactly as table/verify_pipeline.R does,
hashes it, rejects duplicates, runs ca_verify at strength t under a
wall-clock budget (or a column-window screen for very large checks),
and compares N with the best known N in table/ca_table.csv.

It writes report.md, summary.json and, when every claim passes, the
rows to append (ca_table_rows.csv, manifest_rows.csv) and the
canonical array files (arrays/) into the output directory. With
--apply it also appends the rows to the table and copies the arrays
into table/arrays; without --apply nothing under the table directory
is touched.

A claim whose full check does not fit the table workflow's budget per array
(external_array.deferred, since 2026-12-07) is screened on a pull request, and
if the screen runs out of time it is marked deferred, not failed. With --apply
it is not screened: it is entered only with the sharded exact check of
certificate-check.yml (tools/check_upgrades.py, kind "claims"), given with
--exact-result; without that result the submission waits.

Standard library only. Exit status: 0 every claim passed, 1 otherwise,
2 usage or setup error, 4 with --apply when every claim passed but a claim
still waits for its sharded exact check (nothing is entered).

Usage:
  check_submission.py SUBMISSION_DIR [options]
  check_submission.py --selftest [--table-dir DIR]
"""
import argparse
import collections
import csv
import datetime
import gzip
import hashlib
import io
import itertools
import json
import math
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "table"))
from ca_table import counted  # noqa: E402  (the one definition of the counted rows)
sys.path.insert(0, os.path.join(REPO, "tools"))
import builds_on  # noqa: E402  (references.csv and the builds_on field)
import provenance  # noqa: E402  (HOW.md, named constructions, no withdrawn bases)

CLAIMS_HEADER = ["t", "v", "k", "N", "file", "source_detail", "construction",
                 "builds_on", "credit", "notes"]
# the header before builds_on (2026-11); accepted only for the submissions in
# submissions/BUILDS_ON_EXEMPT.txt, opened before the field existed, whose
# builds_on the maintainer fills in
PREV_CLAIMS_HEADER = ["t", "v", "k", "N", "file", "source_detail", "construction",
                      "credit", "notes"]
OLD_CLAIMS_HEADER = ["t", "v", "k", "N", "file", "source_detail", "credit", "notes"]
TABLE_HEADER = ["t", "v", "k", "N", "tier", "source_id", "source_detail",
                "snapshot_id", "array_sha256", "verify_stamp", "entered",
                "notes", "lb", "lb_evidence", "construction", "builds_on",
                "family_sha256"]
# family_sha256 (since 2026-11-02): the identity of the covering perfect hash family that gives a
# certificate row (tools/cphf_cert.py); empty in every row this script writes
MANIFEST_HEADER = ["file", "t", "v", "k", "N", "status", "sha256",
                   "source_id", "source_detail", "verify_stamp", "constant_rows", "status_at_entry"]
SOURCE_ID = "S7"
SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,200}$")
# Size limits. GitHub refuses files over 100 MiB and warns above 50 MiB
# (docs.github.com, "About large files on GitHub"); the table stores
# every accepted array, so one submission must stay well inside that.
# Larger arrays go by arrangement (submissions/README.md, "Size limits").
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_SUBMISSION_BYTES = 200 * 1024 * 1024
# Arrays above this size (canonical text) are stored in table/arrays gzip-compressed (CA_N_t_k_v.txt.gz,
# gzip header time 0, so the file is reproducible); the MANIFEST hash stays the hash of the text.
GZIP_ABOVE = int(os.environ.get("CA_GZIP_ABOVE", 1024 * 1024))
# Full check or screen. An array is verified in full when predict_verify_seconds (below) says that
# ca_verify needs at most FULL_FRACTION of the budget per array, and screened otherwise. The full
# run keeps the whole budget as its timeout, so an array the model underestimates still gets the
# exhaustive check if it finishes, and falls back to the screen when it does not.
# Until 2026-11-02 the decision was C(k,t) * v^t <= SCREEN_THRESHOLD, which ignores N; the
# threshold is still accepted on the command line as an extra limit (0 or less turns it off).
FULL_FRACTION = 0.4
SCREEN_THRESHOLD = 0         # deprecated, off (the decision is by predicted time, see above)
CA_VERIFY_MAX_V = 127        # ca_verify stores symbols as int8
CA_VERIFY_MAX_VT1 = 1 << 26  # ca_verify refuses v^(t-1) above this (its class tables)
# The scope of the table (submissions/README.md, "What the table covers"): strengths 2 to 6 with
# alphabets up to 25, binary arrays at strengths 7 to 10, widths up to 100,000. A claim outside it
# is refused before anything else is read; check_certificates.py and consistency.py use the same limits.
SCOPE_T = (2, 6)
SCOPE_T_BINARY = (7, 10)
SCOPE_V_MAX = 25
SCOPE_K_MAX = 100000


def scope_problem(t, v, k):
    """None if (t, v, k) is inside the table's scope, otherwise the reason it is not"""
    out = []
    if SCOPE_T_BINARY[0] <= t <= SCOPE_T_BINARY[1]:
        if v != 2:
            out.append("strength t=%d is for binary arrays only (v=%d)" % (t, v))
    elif not SCOPE_T[0] <= t <= SCOPE_T[1]:
        out.append("strength t=%d is outside %d to %d" % (t, SCOPE_T[0], SCOPE_T_BINARY[1]))
    if v > SCOPE_V_MAX:
        out.append("alphabet v=%d is above %d" % (v, SCOPE_V_MAX))
    if k > SCOPE_K_MAX:
        out.append("width k=%d is above %s" % (k, format(SCOPE_K_MAX, ",")))
    if not out:
        return None
    return ("out of scope: %s (the table covers strengths %d to %d with alphabets up to %d, binary arrays "
            "at strengths %d to %d, and widths up to %s; see submissions/README.md, \"What the table covers\")"
            % ("; ".join(out), SCOPE_T[0], SCOPE_T[1], SCOPE_V_MAX, SCOPE_T_BINARY[0], SCOPE_T_BINARY[1],
               format(SCOPE_K_MAX, ",")))

# Cost model of ca_verify (version 2), calibrated 2026-11-02 on this repository's 2-vCPU VM
# (Intel Xeon 2.1 GHz, AVX2 kernels, gcc 13.3, 2 threads) against wall-clock runs of synthetic
# arrays. The arrays, the fit and its errors are in tools/BENCH_ca_verify.md ("Predicted time").
# The model follows the program. Every t-set is a (t-1)-prefix plus a larger column d, and the
# prefixes whose largest column is c number C(c, t-2). For such a prefix the kernel walks the N
# rows (split into v^(t-1) classes) once per 256-column chunk past c with one 256-bit load per
# chunk (binary planes), once per chunk and value (value planes), or once per 32-byte unit of
# one-hot lanes past c. Each class also costs a fixed amount per chunk pass, and when
# v^(t-1) * ceil(N/64) > 8N the classes come from a counting sort that reads N entries per
# prefix. COST_NS gives nanoseconds of one thread per unit of each term; COST_SAFETY covers the
# spread of the fit and runners slower than the calibration machine.
COST_NS = dict(
    read=12.0,        # per entry of the array (parsing and building the planes)
    bin_load=0.61,    # binary kernel, per row per 256-column chunk
    gen_load=0.71,    # value planes, per row per chunk per value
    oh_load=1.06,     # one-hot lanes, per row per 32-byte unit
    cls=3.2,          # per class per pass, and per 64-bit word of class bitsets
    sort=2.6,         # counting sort, per row per prefix
    far=3.6,          # extra per load when the planes exceed 2 MiB (scaled, see below)
)
COST_SAFETY = 2.0
COST_STARTUP = 0.05  # seconds, process start and allocation


def verify_cost_terms(N, t, v, k, wildcards=False):
    """The terms of the cost model for ca_verify on an N x k array over v
    symbols at strength t, as a dict keyed like COST_NS (counts, not times),
    with the kernel ca_verify will pick. Mirrors the choices in ca_verify.c."""
    W = (N + 63) // 64
    nch_all = ((k + 63) // 64 + 3) // 4
    vt1 = v ** (t - 1)
    binary = v == 2 and not wildcards
    bitset = vt1 * W <= 8 * N
    onehot = False
    if not binary and v <= 64:
        lb = 8 if v <= 8 else 16 if v <= 16 else 32 if v <= 32 else 64
        cand = k / t
        onehot = cand * lb / 256.0 < v * max(1.0, cand / 256.0)
    if onehot:
        cpu = 256 // lb
        nu = (k + cpu - 1) // cpu
    plane_bytes = 32 * N * (nu if onehot else nch_all * (1 if binary else v))
    terms = dict((name, 0.0) for name in COST_NS)
    terms["read"] = float(N) * k
    # prefixes with largest column c: C(c, t-2) of them, c = t-2 .. k-2 (t = 1: one, c = -1)
    if t == 1:
        groups = [(-1, 1)]
    else:
        groups = []
        m = 1                                   # C(c, t-2) for c = t-2
        for c in range(t - 2, k - 1):
            groups.append((c, m))
            m = m * (c + 1) // (c + 1 - (t - 2))
    for c, m in groups:
        nch = nch_all - ((c + 1) >> 8)
        if binary:
            terms["bin_load"] += m * N * nch
            terms["cls"] += m * vt1 * (2 * W + nch // 4 + (nch % 4) // 2 + nch % 2)
        elif onehot:
            units = nu - (c + 1) // cpu
            terms["oh_load"] += m * N * units
            terms["cls"] += m * vt1 * (W + units // 4 + units % 4)
        else:
            terms["gen_load"] += m * N * nch * v
            terms["cls"] += m * vt1 * (W + nch * v)
        if not binary and not bitset:
            terms["sort"] += m * N
    if plane_bytes > (2 << 20):
        # loads from beyond a 2 MiB cache cost more, the more so up to 32 MiB of planes
        ramp = min(1.0, math.log2(plane_bytes / float(2 << 20)) / 4.0)
        terms["far"] = ramp * (terms["bin_load"] + terms["gen_load"] + terms["oh_load"])
    terms["kernel"] = "binary planes" if binary else "one-hot lanes" if onehot else "value planes"
    return terms


def full_or_screen(N, t, v, k, threads, budget, window, threshold=0, wildcards=False):
    """Returns ('full', '') when the array is to be checked exhaustively and
    ('screen', why) when it is to be screened. It is screened when the
    predicted time is above FULL_FRACTION of the budget per array, or (the
    deprecated rule, when threshold > 0) when C(k,t) * v^t is above threshold.
    Arrays of at most window columns are always checked in full."""
    if k <= window:
        return "full", ""
    pred = predict_verify_seconds(N, t, v, k, threads, wildcards)
    if pred > FULL_FRACTION * budget:
        return "screen", ("predicted time of the full check %s is above %d percent of the "
                          "budget per array (%s)" % (fmt_secs(pred), round(100 * FULL_FRACTION),
                                                     fmt_secs(budget)))
    work = math.comb(k, t) * v ** t
    if threshold and threshold > 0 and work > threshold:
        return "screen", ("estimated work C(%d,%d)*%d^%d = %.3g exceeds the screen "
                          "threshold %.3g" % (k, t, v, t, work, threshold))
    return "full", ""


def verify_memory_bytes(N, t, v, k, threads=1, wildcards=False):
    """the memory ca_verify allocates for an N x k array at strength t over v symbols on `threads`
    threads, following its own choices (ca_verify.c, "build bitsets and planes" and "threads"):
    shared, the array, the column bitsets X, the bit planes or one-hot lanes; per thread, the prefix
    bitsets R[j] (j up to t-2, or t-1 on the binary and class-bitset paths) and the row buffers"""
    W = (N + 63) // 64
    NCH = ((k + 63) // 64 + 3) // 4
    vt1 = v ** (t - 1)
    binary_fast = v == 2 and not wildcards
    bitset_classes = vt1 * W <= 8 * N
    onehot, LB = False, 8
    if not binary_fast and v <= 64:
        LB = 8 if v <= 8 else 16 if v <= 16 else 32 if v <= 32 else 64
        cand = k / float(t)
        onehot = cand * LB / 256.0 < v * max(1.0, cand / 256.0)
    nu = (k + 256 // LB - 1) // (256 // LB)
    shared = N * k + k * v * W * 8 + 2 * W * 8 + NCH * 4 * 8
    shared += N * nu * 32 if onehot else (1 if binary_fast else v) * NCH * N * 4 * 8
    per = 0
    for j in range(t):
        if j == t - 1 and j > 0 and not binary_fast and not bitset_classes:
            break
        per += v ** j * W * 8
    per += 2 * NCH * 4 * 8 + v * 4 * 8 + (N + 8 * W + 8) * 4 + (N + 1) * 5 + (v + 2) * 8 + k * 16
    per += nu * 32 if onehot else 0
    return shared + threads * per + VERIFY_FIXED_BYTES


VERIFY_FIXED_BYTES = 24 * 2 ** 20     # the process, its input buffer and small tables: about 21 MB measured


def predict_verify_seconds(N, t, v, k, threads=2, wildcards=False):
    """Predicted wall-clock seconds of a full ca_verify run (version 2) on a
    covering array with these parameters, including COST_SAFETY. Arrays with
    many gaps take longer (each gap is listed), but they fail either way."""
    terms = verify_cost_terms(N, t, v, k, wildcards)
    ns = terms["read"] * COST_NS["read"]
    work = sum(terms[name] * COST_NS[name] for name in COST_NS if name != "read")
    return COST_SAFETY * (COST_STARTUP + 1e-9 * (ns + work / max(1, threads)))


class ClaimError(Exception):
    """A problem that fails one claim; the message goes into the report."""


# ---------------------------------------------------------------------------
# Reading claims.csv
# ---------------------------------------------------------------------------

ARRAY_NAME_FORMS = (
    re.compile(r"^CA_(\d+)_(\d+)_(\d+)_(\d+)(?:_[0-9a-f]+)?\.txt(?:\.gz)?$"),   # CA_N_t_k_v.txt
    re.compile(r"^ca(\d+)\.(\d+)\.(\d+)\.(\d+)\.txt(?:\.gz)?$", re.I),       # caN.t.k.v.txt (CAs)
)


def array_name_params(name):
    """(N, t, k, v) read from a file name of a known form, or None."""
    for form in ARRAY_NAME_FORMS:
        m = form.match(name)
        if m:
            return tuple(int(x) for x in m.groups())
    return None


def read_claims_file(cpath, sub):
    """The header (stripped) and data rows of claims.csv, and a list of the changes made to read
    it. Forgiving of what spreadsheet programs and R write, where the reading is unambiguous: the
    columns in any order, R's unnamed first column of row numbers (dropped), the value NA in notes (read as
    empty), and a missing file column when each claim matches exactly one array file of the
    folder by its name (CA_N_t_k_v.txt or caN.t.k.v.txt)."""
    adjusted = []
    # UTF-8 and commas only: the credit check, the method review and the table workflow read the
    # file too, by column name, and a second reading here could disagree with theirs
    raw = open(cpath, "rb").read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ClaimError("claims.csv is not UTF-8 text; save it as \"CSV UTF-8\" (Excel) or with "
                         "write.csv(..., fileEncoding = \"UTF-8\") (R), or email the arrays instead")
    first = text.split("\n", 1)[0]
    if first.count(";") > first.count(","):
        raise ClaimError("claims.csv separates its fields with semicolons; save it with commas "
                         "(in R, write.csv rather than write.csv2), or email the arrays instead")
    try:
        recs = [r for r in csv.reader(io.StringIO(text, newline=""))]
    except csv.Error as e:
        raise ClaimError("claims.csv cannot be read as CSV: %s" % e)
    if not recs:
        return [], [], adjusted
    if any(h != h.strip() for h in recs[0]):
        # the credit check and the method review read columns by their exact names
        raise ClaimError("claims.csv header has spaces around a column name (%s); remove them"
                         % ",".join(recs[0]))
    header = list(recs[0])
    body = recs[1:]
    data = [r for r in body if any(x.strip() for x in r)]
    if header and header[0] == "" and data and all(
            len(r) == len(header) and r[0].strip() == str(i) for i, r in enumerate(data, 1)):
        header = header[1:]
        body = [r[1:] if any(x.strip() for x in r) else r for r in body]
        adjusted.append("dropped R's first column of row numbers in claims.csv")
    if len(set(header)) != len(header):
        dup = sorted({h for h in header if header.count(h) > 1})
        raise ClaimError("claims.csv has the column %s more than once" % ", ".join(dup or ["(empty)"]))
    want = set(CLAIMS_HEADER)
    have = set(header)
    if have == want - {"file"} and len(header) == len(CLAIMS_HEADER) - 1:
        files = [f for f in sorted(os.listdir(sub)) if array_name_params(f)]
        filled, ok = [], True
        for r in body:
            if not any(x.strip() for x in r):
                filled.append(r)
                continue
            d = dict(zip(header, r))
            try:
                key = (int(d["N"]), int(d["t"]), int(d["k"]), int(d["v"]))
            except (KeyError, ValueError):
                ok = False
                break
            match = [f for f in files if array_name_params(f) == key]
            if len(match) != 1:
                ok = False
                adjusted.append("MISSING_FILE:CA(%d; %d, %d, %d)" % key)
                break
            filled.append(r + [match[0]])
        if ok:
            header = header + ["file"]
            body = filled
            adjusted.append("filled in the file column from the array file names")
    if set(header) == want and header != CLAIMS_HEADER:
        idx = [header.index(c) for c in CLAIMS_HEADER]
        body = [[r[i] for i in idx] if len(r) == len(header) else r for r in body]
        header = list(CLAIMS_HEADER)
        adjusted.append("put the claims.csv columns in the standard order")
    if header == CLAIMS_HEADER:
        # R writes NA for an empty cell: read it as empty, so a required field that is NA fails
        for r in body:
            if len(r) == len(header):
                for i, x in enumerate(r):
                    if x.strip() == "NA":
                        r[i] = ""
    return header, body, adjusted


# ---------------------------------------------------------------------------
# Parsing and canonical form
# ---------------------------------------------------------------------------

WILDCARD_TOKENS = {"-", "*", "x", "X", "-1"}
TOKEN_SPLIT = re.compile(r"[ \t,;\r\n]+")
# a submitted array file is plain text of at most 50 MiB (Size limits); the text is read up to that
MAX_TEXT_BYTES = 50 * 1024 * 1024
HEADER_NAME = re.compile(r"[A-Za-z_.][A-Za-z0-9_.]*")


def open_array_text(path):
    """A text stream over an array file, with a byte order mark removed. A gzip-compressed file is
    refused: the 50 MiB limit is on the plain text, and a larger array goes in a deposit."""
    with open(path, "rb") as f:
        magic = f.read(2)
    if magic == b"\x1f\x8b":
        raise ClaimError("the array file is gzip-compressed; submit it as plain text (at most 50 MiB), "
                         "or put a larger array in a deposit (see \"Which route to use\")")
    return open(path, "r", encoding="utf-8-sig", errors="strict")


def parse_array(path, v, adjusted=None):
    """Read an array file with the conventions of ca_verify.c.

    Entries are separated by spaces, tabs, commas or semicolons; blank lines are
    skipped; NA (any case), '-', '*', 'x', 'X' and -1 are don't-care.
    Symbols are 0..v-1 or 1..v. Unlike ca_verify, any other token is an
    error instead of being skipped. Returns (rows, shifted) with rows a
    list of lists of int (None for don't-care), already 0-based.

    Forgiving of what R and other tools write, where the reading is unambiguous: entries may be in
    double quotes, a first line of column names (V1 V2 ...) is
    skipped, and a first column that is exactly 1, 2, ..., N is taken as row numbers and dropped (a
    symbol column never holds N > v distinct values). Each such change is added to `adjusted`.
    """
    try:
        size = os.path.getsize(path)
    except OSError as e:
        raise ClaimError("cannot read array file: %s" % e)
    if size > MAX_FILE_BYTES:
        raise ClaimError("array file is %.1f MiB, above the %d MiB limit per "
                         "file (see \"Size limits\" in submissions/README.md)"
                         % (size / 1048576.0, MAX_FILE_BYTES // 1048576))
    rows = []
    width = None
    lo, hi = None, None
    seen_bytes = 0
    try:
        f = open_array_text(path)
    except OSError as e:
        raise ClaimError("cannot read array file: %s" % e)
    with f:
        for lineno, line in enumerate(f, 1):
            seen_bytes += len(line)
            if seen_bytes > MAX_TEXT_BYTES:
                raise ClaimError("array file holds more than %d MiB of text"
                                 % (MAX_TEXT_BYTES // 1048576))
            raw_toks = [s for s in TOKEN_SPLIT.split(line) if s]
            toks = [s.strip('"') for s in raw_toks]
            if any(not s for s in toks):
                raise ClaimError("line %d: an empty quoted entry (\"\"); write a don't-care as NA" % lineno)
            if not toks:
                continue
            if not rows and width is None and all(
                    HEADER_NAME.fullmatch(s) and s.upper() != "NA" and s not in WILDCARD_TOKENS
                    for s in toks):
                if adjusted is not None:
                    adjusted.append("skipped a first line of column names")
                continue
            row = []
            for tok in toks:
                if tok in WILDCARD_TOKENS or tok.upper() == "NA":
                    row.append(None)
                    continue
                if not re.fullmatch(r"-?[0-9]+", tok):
                    raise ClaimError("line %d: entry %r is not a symbol or a "
                                     "don't-care mark" % (lineno, tok[:20]))
                val = int(tok)
                if val < 0:
                    raise ClaimError("line %d: negative symbol %d (only -1 "
                                     "is allowed, as don't-care)" % (lineno, val))
                row.append(val)
                lo = val if lo is None or val < lo else lo
                hi = val if hi is None or val > hi else hi
            if width is None:
                width = len(row)
            elif len(row) != width:
                raise ClaimError("line %d: ragged row, %d entries where the "
                                 "first row has %d" % (lineno, len(row), width))
            rows.append(row)
    if not rows:
        raise ClaimError("array file holds no rows")
    if width >= 2 and len(rows) > v and all(r[0] == i for i, r in enumerate(rows, 1)):
        rows = [r[1:] for r in rows]
        vals = [x for r in rows for x in r if x is not None]
        lo, hi = (min(vals), max(vals)) if vals else (None, None)
        if adjusted is not None:
            adjusted.append("dropped a first column of row numbers 1..%d" % len(rows))
    shifted = False
    if lo is None:
        raise ClaimError("every entry of the array is a don't-care")
    elif lo == 0 and hi <= v - 1:
        pass                              # 0-based
    elif lo >= 1 and hi == v:
        shifted = True                    # 1-based, as ca_verify auto-shifts
    elif hi > v or (lo == 0 and hi == v):
        raise ClaimError("symbols out of range for v=%d (saw %d..%d)" % (v, lo, hi))
    else:
        raise ClaimError("symbol range %d..%d is ambiguous for v=%d (neither 0 "
                         "nor %d occurs); write the array 0-based" % (lo, hi, v, v))
    if shifted:
        rows = [[None if x is None else x - 1 for x in r] for r in rows]
    return rows, shifted


def canon_serialize(rows):
    """Exactly verify_pipeline.R::canon_serialize on a 0-based matrix:
    one run per line, space separated, NA for don't-care, newline after
    every line including the last, no header, no trailing whitespace."""
    return "".join(" ".join("NA" if x is None else str(x) for x in r) + "\n"
                   for r in rows)


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


BATCH_MINUTES = 120.0   # the checking time one submission may take in a run; the claims past it are checked in shards


def overflow_indices(dims, threads, budget):
    """The positions (0-based, in claims.csv order) of the claims past the checking time one submission may
    take in a run (BATCH_MINUTES, since 2026-12-08). dims holds (N, t, v, k) for each claim, or None for one
    that cannot be read. The cost of a claim is its predicted full check, or the budget per array for one
    whose full check does not fit it (it is screened on a pull request). From the first claim that would go
    past BATCH_MINUTES on, every claim is checked exactly in shards after the merge (certificate-check.yml),
    as a claim too slow for the budget per array is: the pull request marks it deferred, and on main it is
    entered only with that result. The first claim is never one of them. check_upgrades.py plans the same
    claims, so the two always agree."""
    import external_array as ea
    used, out = 0.0, set()
    for i, d in enumerate(dims):
        if d is None:
            continue
        if out:
            out.add(i)
            continue
        N, t, v, k = d
        if ea.deferred(N, t, v, k, threads, budget):
            cost = budget
        else:
            cost = max(predict_verify_seconds(N, t, v, k, threads, w) for w in (False, True))
        if used > 0 and used + cost > BATCH_MINUTES * 60.0:
            out.add(i)
            continue
        used += cost
    return out


def claim_dims(raw):
    """(N, t, v, k) of a claims.csv record, or None when they are not integers"""
    try:
        return tuple(int(raw[x]) for x in ("N", "t", "v", "k"))
    except (KeyError, TypeError, ValueError):
        return None


def sharded_after_merge(N, t, v, k, threads, budget):
    """True when the full check of this claim does not fit the budget per array: on main it is checked
    exactly in shards by certificate-check.yml (tools/check_upgrades.py, a plan of kind "claims"), the
    same rule as for an array in a deposit (tools/external_array.py, deferred; since 2026-12-07)."""
    import external_array as ea
    return ea.deferred(N, t, v, k, threads, budget)


def waiting_lines(claims, ctx):
    """the claims.csv lines of the claims that on main wait for their sharded exact check (the rule of check_claim)"""
    out = []
    for cl in claims:
        d = claim_dims(cl["raw"])
        if d is None or not (2 <= d[1] <= d[3] and d[2] >= 2 and d[0] >= 1) or scope_problem(*d[1:]):
            continue                            # check_claim refuses it
        if cl.get("overflow") or sharded_after_merge(d[0], d[1], d[2], d[3], ctx["threads"], ctx["budget"]):
            out.append(cl["line"])
    return out


def load_sharded(rdir, slug):
    """The sharded exact checks of this submission's slow claims, decided again from the shard outputs kept
    with the result, with the tools of this commit: {array sha256: (outcome, how)}, for the claims the plan
    checked exactly. A claim planned but over the budget of the shards is absent (it is screened)."""
    import check_upgrades as cu
    res = json.load(open(os.path.join(rdir, "result.json"), encoding="utf-8"))
    if res.get("slug") != slug or res.get("kind") != "claims":
        raise SystemExit("%s is not the sharded result of %s" % (rdir, slug))
    plan = {p["index"]: p for p in res["plan"]["entries"]}
    out = {}
    for x in res.get("entries", []):
        p = plan[x["index"]]
        if not p["exact"]:
            continue
        outcome, how = cu.decide(p, [t for _, t in cu.read_tasks(os.path.join(rdir, "tasks"), p["index"])])
        if outcome != x["outcome"]:
            raise SystemExit("the shard outputs of %s say %s, the result says %s" % (p["sha256"][:12], outcome,
                                                                                   x["outcome"]))
        out[p["sha256"]] = (outcome, cu.deposit_text(how))
    return out


def canonical_of_file(path, v):
    rows, _ = parse_array(path, v)
    text = canon_serialize(rows)
    return rows, text, sha256_text(text)


# ---------------------------------------------------------------------------
# Table access
# ---------------------------------------------------------------------------

def load_table(table_dir):
    with open(os.path.join(table_dir, "ca_table.csv"), newline="",
              encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        if reader.fieldnames != TABLE_HEADER:
            raise SystemExit("table/ca_table.csv header is %s, this checker "
                             "writes %s" % (reader.fieldnames, TABLE_HEADER))
    with open(os.path.join(table_dir, "MANIFEST.csv"), newline="",
              encoding="utf-8") as f:
        mreader = csv.DictReader(f)
        manifest = list(mreader)
        if mreader.fieldnames != MANIFEST_HEADER:
            raise SystemExit("table/MANIFEST.csv header is %s, this checker "
                             "writes %s" % (mreader.fieldnames, MANIFEST_HEADER))
    return rows, manifest


# ---------------------------------------------------------------------------
# Similarity (disguised copies) and prior work to cite
# ---------------------------------------------------------------------------

FP_MAX_WORK = 4 * 10**7     # entries examined by the fingerprint, at most


def fingerprint(rows):
    """A fingerprint of an array that does not change when its rows are
    reordered, its columns are reordered, or the symbols of any column are
    renamed: the sorted symbol counts of every column, the sorted cell counts
    of every pair of columns, and the distribution of Hamming distances
    between rows. Equal fingerprints mean the arrays are very likely the same
    array relabelled; it is a flag for the maintainer, not a proof. Returns
    None when the array is too large to fingerprint within FP_MAX_WORK."""
    n, k = len(rows), len(rows[0])
    pair_work = k * (k - 1) // 2 * n
    dist_work = n * (n - 1) // 2 * k
    if pair_work > FP_MAX_WORK:
        return None
    cols = [tuple(-1 if x is None else x for x in c) for c in zip(*rows)]
    colprof = sorted(tuple(sorted(collections.Counter(c).values())) for c in cols)
    pairprof = []
    for i in range(k):
        ci = cols[i]
        for j in range(i + 1, k):
            pairprof.append(tuple(sorted(collections.Counter(zip(ci, cols[j])).values())))
    pairprof.sort()
    parts = [str(n), str(k), repr(colprof), repr(pairprof)]
    if dist_work <= FP_MAX_WORK:
        rr = [tuple(-1 if x is None else x for x in r) for r in rows]
        dist = collections.Counter()
        for a in range(n):
            ra = rr[a]
            for b in range(a + 1, n):
                dist[sum(1 for x, y in zip(ra, rr[b]) if x != y)] += 1
        parts.append(repr(sorted(dist.items())))
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:32]


def read_table_array(table_dir, name, v):
    path = os.path.join(table_dir, "arrays", name)
    if name.endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return [[None if x == "NA" else int(x) for x in line.split()] for line in f if line.strip()]
    return parse_array(path, v)[0]


def similar_known(rows, v, ctx):
    """Known arrays with the same N, k and v whose fingerprint equals this
    array's: arrays on file in the table, and the arrays withdrawn on
    2026-10-27 (table/withdrawn_fingerprints.csv) and the related data sets of the CAs package
    (table/tj_fingerprints.csv). Returns a list of texts."""
    n, k = len(rows), len(rows[0])
    cand_table = [m for m in ctx["manifest"] if int(m["v"]) == v and int(m["k"]) == k and int(m["N"]) == n]
    cand_wd = [w for w in ctx["withdrawn_fp"] if int(w["v"]) == v and int(w["k"]) == k and int(w["N"]) == n]
    if not cand_table and not cand_wd:
        return [], "no known array with the same N, k and v"
    fp = fingerprint(rows)
    if fp is None:
        return [], ("%d known arrays have the same N, k and v, but the array is too large "
                    "for the fingerprint" % (len(cand_table) + len(cand_wd)))
    found = []
    for m in cand_table:
        try:
            other = fingerprint(read_table_array(ctx["table_dir"], m["file"], v))
        except (OSError, ClaimError, ValueError):
            continue
        if other == fp:
            found.append("table/arrays/%s (%s)" % (m["file"], m["source_detail"]))
    for w in cand_wd:
        if w["fingerprint"] == fp:
            found.append("withdrawn array %s (%s)" % (w["file"], w["source_detail"]))
    checked = "compared by fingerprint with %d known arrays of the same N, k and v" % (
        len(cand_table) + len(cand_wd))
    return found, checked


def replacement_text(manifest, t, v, k, n):
    """Where to start instead of a withdrawn array of N rows: the smallest array on file in the
    table with the same t and v, at least k columns and at most n rows."""
    best = None
    for m in manifest:
        if int(m["t"]) != t or int(m["v"]) != v or int(m["k"]) < k or int(m["N"]) > n:
            continue
        key = (int(m["N"]), int(m["k"]))
        if best is None or key < best[0]:
            best = (key, m["file"])
    if best is None:
        return ("The table has no array on file at this size yet, so a new construction of "
                "CA(%d; %d, %d, %d) is welcome." % (n, t, k, v))
    (bn, bk), f = best
    return ("The table has a replacement on file, table/arrays/%s (CA(%d; %d, %d, %d)); start from "
            "that one instead." % (f, bn, t, bk, v))


def load_withdrawn_fp(table_dir):
    path = os.path.join(table_dir, "withdrawn_fingerprints.csv")
    if not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_references(table_dir):
    return builds_on.load(table_dir)


def exempt_slugs():
    path = os.path.join(REPO, "submissions", "BUILDS_ON_EXEMPT.txt")
    if not os.path.isfile(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return {ln.strip() for ln in f if ln.strip() and not ln.startswith("#")}


def cite_text(cl, ctx):
    """Prior work to cite for this claim: the source of the entry it is
    compared with, any reference whose pattern matches that entry or the
    claim's own construction and source, and the table itself."""
    out = []
    r = cl.get("previous_row")
    texts = []
    if r is not None:
        if r["source_id"] == "S1":
            out.append("the previous best is an entry of the Colbourn tables (November 2024 "
                       "status, preserved in the CAs package as colbournBigFrame), labelled "
                       "\"%s\"" % r["construction"])
        elif r.get("snapshot_id", "").startswith(("doi:", "arXiv:")):
            out.append("the previous best is from %s" % r["snapshot_id"])
        else:
            out.append("the previous best is a %s row of this table (%s, entered %s)"
                       % (r["tier"], r["source_detail"], r["entered"]))
        texts.append(r.get("construction", "") + " " + r.get("source_detail", "") + " " + r.get("notes", ""))
    refs = ctx["references"]
    ids = list(cl.get("builds_on_ids") or [])
    if r is not None:
        for rid in (r.get("builds_on") or "").split(";"):
            if rid in refs and rid not in ids:
                ids.append(rid)
    for rid in ids:
        out.append(builds_on.citation(rid, refs))
    for link in cl.get("builds_on_new") or []:
        out.append("the method of this submission, described at %s" % link)
    out.append("this table: C. Smolen, ca-tools, https://github.com/chrispbsmolen/ca-tools, "
               "with the commit used")
    return out


def best_known(rows, t, v, k):
    """Stair-step lookup over the counted rows (table/ca_table.py counted():
    CITED and VERIFIED, less retracted rows): the minimum N over rows with the
    same t and v and k' >= k. Returns (N, row) or (None, None)."""
    best, best_row = None, None
    for r in counted(rows):
        if int(r["t"]) != t or int(r["v"]) != v or int(r["k"]) < k:
            continue
        n = int(float(r["N"]))
        if best is None or n < best:
            best, best_row = n, r
    return best, best_row


# ---------------------------------------------------------------------------
# Running ca_verify
# ---------------------------------------------------------------------------

MISSING_RE = re.compile(r"missing: columns \(([0-9,]+)\) tuple \(([0-9,]+)\)")


def run_ca_verify(ca_verify, path, t, v, threads, timeout, memory_limit=None):
    """Returns dict(outcome=verified|gaps|error|timeout, seconds, missing,
    summary, stderr). memory_limit (bytes): cap on the address space of ca_verify, so that
    it fails on its own instead of being taken by the memory killer with the whole job."""
    start = time.monotonic()
    pre = None
    if memory_limit:
        def pre():
            try:
                import resource
                resource.setrlimit(resource.RLIMIT_AS, (memory_limit, memory_limit))
            except (ImportError, ValueError, OSError):
                pass
    try:
        p = subprocess.run([ca_verify, path, str(t), str(v), str(threads)],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, timeout=max(1.0, timeout), preexec_fn=pre)
    except subprocess.TimeoutExpired:
        return dict(outcome="timeout", seconds=time.monotonic() - start,
                    missing=[], summary="", stderr="")
    secs = time.monotonic() - start
    out = p.stdout.strip().splitlines()
    missing = []
    for line in out:
        m = MISSING_RE.search(line)
        if m:
            missing.append(([int(c) for c in m.group(1).split(",")],
                            [int(s) for s in m.group(2).split(",")]))
    outcome = {0: "verified", 1: "gaps"}.get(p.returncode, "error")
    if outcome == "error" and killed_for_memory(p.returncode, p.stderr):
        left = timeout - secs
        r = count_check(path, t, v, left)
        r["seconds"] += secs
        r["stderr"] = ("ca_verify stopped (return code %d); %s"
                       % (p.returncode, r["stderr"])).strip()
        return r
    return dict(outcome=outcome, seconds=secs, missing=missing,
                summary=out[0] if out else "", stderr=p.stderr.strip())


# ---------------------------------------------------------------------------
# Exact counting when ca_verify runs out of memory
# ---------------------------------------------------------------------------

COUNT_MAX_CELLS = 400 * 1000 * 1000     # C(k,t) * N row visits
COUNT_MAX_TUPLES = 1 << 30               # v^t


def claim_stamp(cl, stamp):
    """The verify stamp of one claim: the run's stamp, with "exact count"
    in place of "ca_verify" when the exact count did the check."""
    if cl.get("counted"):
        return stamp.replace("ca_verify ", "exact count ", 1)
    return stamp


def killed_for_memory(returncode, stderr):
    """True when ca_verify ended from a kill signal (the kernel's out of
    memory killer sends SIGKILL) or reported a failed allocation."""
    if returncode is None:
        return False
    if returncode < 0 or returncode in (137, 134):
        return True
    low = (stderr or "").lower()
    return "alloc" in low or "out of memory" in low


def read_columns(path, v):
    """Columns of an array file as lists of 0-based symbols. Returns
    (columns, N), or a string saying why the file cannot be counted here
    (don't-care entries, ragged rows, symbols out of range)."""
    cols = None
    lo, hi = None, None
    with open(path, "r", encoding="utf-8", errors="strict") as f:
        for lineno, line in enumerate(f, 1):
            toks = [s for s in TOKEN_SPLIT.split(line) if s]
            if not toks:
                continue
            if cols is None:
                cols = [[] for _ in toks]
            elif len(toks) != len(cols):
                return "line %d: ragged row" % lineno
            for c, tok in zip(cols, toks):
                if not tok.isdigit():
                    return "line %d: entry %r is not a symbol" % (lineno, tok[:20])
                c.append(int(tok))
    if not cols:
        return "array file holds no rows"
    lo = min(min(c) for c in cols)
    hi = max(max(c) for c in cols)
    if lo == 0 and hi <= v - 1:
        pass
    elif lo >= 1 and hi == v:
        cols = [[x - 1 for x in c] for c in cols]
    else:
        return "symbols %d..%d do not fit v=%d" % (lo, hi, v)
    return cols, len(cols[0])


def count_check(path, t, v, timeout):
    """Exact check without ca_verify: for every t-set of columns, every one
    of the v^t tuples must appear in some row. Same result dict as
    run_ca_verify."""
    start = time.monotonic()

    def done(outcome, summary, missing=(), note=""):
        return dict(outcome=outcome, seconds=time.monotonic() - start,
                    missing=list(missing), summary=summary, stderr=note)

    vt = v ** t
    if vt > COUNT_MAX_TUPLES:
        return done("error", "", note="exact count not run: v^t = %d" % vt)
    got = read_columns(path, v)
    if isinstance(got, str):
        return done("error", "", note="exact count not run: " + got)
    cols, n = got
    k = len(cols)
    if k < t:
        return done("error", "", note="exact count not run: k=%d < t=%d" % (k, t))
    if math.comb(k, t) * n > COUNT_MAX_CELLS:
        return done("error", "", note="exact count not run: C(%d,%d)*N above %d"
                    % (k, t, COUNT_MAX_CELLS))
    missing = []
    for cset in itertools.combinations(range(k), t):
        if time.monotonic() - start > timeout:
            return done("timeout", "")
        codes = cols[cset[0]]
        for c in cset[1:]:
            codes = [a * v + b for a, b in zip(codes, cols[c])]
        if len(set(codes)) == vt:
            continue
        seen = bytearray(vt)
        for x in codes:
            seen[x] = 1
        x = seen.index(0)
        tup = []
        for _ in range(t):
            x, d = divmod(x, v)
            tup.append(d)
        missing.append((list(cset), tup[::-1]))
        if len(missing) >= 20:
            break
    if missing:
        return done("gaps", "exact count: %d or more column sets miss a tuple"
                    % len(missing), missing, note="exact count")
    return done("verified", "exact count: all %d column sets of size %d cover "
                "all %d tuples, N=%d" % (math.comb(k, t), t, vt, n),
                note="exact count")


def screen_windows(k, sha, count, width):
    """Deterministic random column windows, seeded from the array's hash so
    anyone can rerun exactly the same screen."""
    rng = random.Random(int(sha[:16], 16))
    return [sorted(rng.sample(range(k), width)) for _ in range(count)]


# ---------------------------------------------------------------------------
# Checking one claim
# ---------------------------------------------------------------------------

def fmt_secs(s):
    return "%.1f s" % s if s < 120 else "%.1f min" % (s / 60.0)


def int_field(row, name, lo, hi=None):
    raw = (row.get(name) or "").strip()
    if not re.fullmatch(r"[0-9]+", raw):
        raise ClaimError("claims.csv field %s=%r is not a whole number" % (name, raw))
    val = int(raw)
    if val < lo or (hi is not None and val > hi):
        raise ClaimError("claims.csv field %s=%d is out of range" % (name, val))
    return val


def above_rule_flag(ctx, t, v, k, N):
    """(N', k', law) of the smallest line of table/derived.csv at (t, v) and a width k' >= k when the claim is past
    the baseline's column range of (t, v) and N is above it, else None (CONVENTIONS.md section 6, version 1.4)"""
    import build_frame
    if "baseline_kmax" not in ctx:
        ctx["baseline_kmax"] = build_frame.baseline_kmax(ctx["table_rows"])
        ctx["derived_floor"] = build_frame.derived_floor(ctx["table_dir"])
    if k <= ctx["baseline_kmax"][(t, v)] or build_frame.above_rule(ctx["derived_floor"], t, v, k, N) is None:
        return None
    return build_frame.derived_witness(ctx["table_dir"], t, v, k)


def above_rule_text(c):
    """(the flag, what follows from it) for a claim above a published size rule"""
    w = c["above_rule"]
    return ("above a published size rule: %d vs %s value %d at k' = %d" % (c["N"], w[2], w[0], w[1]),
            "(table/derived.csv, the smallest line at the same t and v and a width k' >= k). The row counts, but "
            "does not widen the counted range of the frame (CONVENTIONS.md section 6); the maintainer decides this "
            "row, and lists it in table/above_rule_rows.csv if it is accepted")


FRAME_EFFECT_MAX = 20    # frame builds per submission for frame_effect (each about 8 s)


def frame_effect(claims, ctx):
    """For each passed claim past the counted range of its t and v (no counted row at k' >= k), the frame lines it
    would let in: the frame is built with and without that one row (tools/build_frame.py) and the derived lines that
    appear are compared with table/derived.csv at k' >= k. Fills c["frame_effect"]; never fails the check."""
    import build_frame
    todo = [c for c in claims if c["passed"] and c.get("comparison") == "exceeds_table"
            and c.get("previous_best") is None]
    for c in todo[FRAME_EFFECT_MAX:]:
        c["frame_effect"] = dict(error="more than %d claims past the counted range, about 8 s each"
                                 % FRAME_EFFECT_MAX)
    todo = todo[:FRAME_EFFECT_MAX]
    if not todo:
        return
    src = os.path.abspath(ctx["table_dir"])     # the links must not depend on the current directory
    def build_with(extra):
        with tempfile.TemporaryDirectory(prefix="caframe-") as d:
            for f in os.listdir(src):
                if f != "ca_table.csv":
                    os.symlink(os.path.join(src, f), os.path.join(d, f))
            with open(os.path.join(d, "ca_table.csv"), "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, TABLE_HEADER, lineterminator="\n")
                w.writeheader()
                w.writerows(ctx["table_rows"] + extra)
            return build_frame.build(d)[0]
    try:
        floor = build_frame.derived_floor(src)
        base = {tuple(l[:4]) for l in build_with([])}
        for c in todo:
            new = {h: "" for h in TABLE_HEADER}
            new.update(t=str(c["t"]), v=str(c["v"]), k=str(c["k"]), N=str(c["N"]), tier="VERIFIED",
                       source_id=SOURCE_ID, source_detail="submission " + ctx["slug"], array_sha256=c["sha256"],
                       verify_stamp=ctx["stamp"], entered=ctx["date"],
                       construction=c["raw"]["construction"].strip() or "submission")
            added = [tuple(int(x) for x in l[:4]) for l in build_with([new])
                     if l[4] == "derived" and tuple(l[:4]) not in base]
            low = [build_frame.floor_at(floor, (t, v), k) for t, v, k, n in added]
            c["frame_effect"] = dict(
                lines=len(added), tv=sorted({(t, v) for t, v, k, n in added}),
                N=(min(x[3] for x in added), max(x[3] for x in added)) if added else None,
                derived=(min(low), max(low)) if added and max(low) < build_frame.INF else None,
                above=sum(1 for x, m in zip(added, low) if m < x[3]))
    except Exception as e:                     # never let this break the check
        for c in todo:
            c.setdefault("frame_effect", dict(error="%s: %s" % (type(e).__name__, e)))


def frame_effect_text(c):
    fe = c["frame_effect"]
    if "error" in fe:
        return "frame lines it would let in: not computed (%s); the maintainer checks by hand" % fe["error"]
    s = ("past every counted row of t = %d, v = %d: with this row the frame gains %d derived line%s"
         % (c["t"], c["v"], fe["lines"], "" if fe["lines"] == 1 else "s"))
    if fe["lines"]:
        s += (" (N %d to %d at %s), %d of them above a line of table/derived.csv at k' >= k (%s)"
              % (fe["N"][0], fe["N"][1], ", ".join("t = %d, v = %d" % x for x in fe["tv"]), fe["above"],
                 "derived.csv gives %d to %d there" % fe["derived"] if fe["derived"] else "derived.csv has none there"))
    if c.get("above_rule"):
        s += "; as the row is above a size rule, the counted range is not widened by it"
    return s


# ---------------------------------------------------------------------------
# Kept verdicts (since 2026-12-09). After a merge, .github/workflows/submission-check.yml checks every new
# submission in a job of its own (--verify-only) and keeps the verdict of each array (--keep-out), with the hash
# of the submission folder it read (tools/intake.py). The save step of table-page.yml enters the submission with
# those verdicts (--kept, --require-kept): whether an array is a covering array does not depend on the table, so
# it is not checked again; what does (duplicates, withdrawn arrays, the comparison, builds_on) is decided again.
# ---------------------------------------------------------------------------

KEPT_FORMAT = "kept-claims-1"
# failures of the array itself, kept like a pass; any other failure (a run out of time, a ca_verify error) is
# not kept, and the next check job tries again
KEPT_FAILURES = ("NOT A COVERING ARRAY", "full verification did not finish", "screen did not finish")
# a time limit is the array's only when the run had the time: a claim cut short by the submission's total budget
# ("not checked: total time budget exhausted") is not kept


def keepable_failure(reason):
    return reason.startswith(KEPT_FAILURES)


def verdict_of(cl, t, v, k, N, outcome, reason, notes):
    return dict(t=t, v=v, k=k, N=N, outcome=outcome, reason=reason, status=cl.get("status"),
                screen=cl.get("screen"), uncovered=cl.get("uncovered"), counted=cl.get("counted"),
                constant_rows=cl.get("constant_rows"), constant_rows_why=cl.get("constant_rows_why"),
                seconds={x: round(y, 3) for x, y in (cl.get("seconds") or {}).items()}, notes=list(notes))


def load_kept(path, slug):
    """{array sha256: verdict} from a file written by --keep-out for this submission"""
    d = json.load(open(path, encoding="utf-8"))
    if d.get("format") != KEPT_FORMAT or d.get("slug") != slug:
        raise SystemExit("%s is not a kept check of the claims of %s" % (path, slug))
    return d["arrays"]


def kept_verdict(ctx, sha, t, v, k, N):
    kept = ctx.get("kept")
    kv = kept.get(sha) if kept else None
    if kv is None or (kv.get("t"), kv.get("v"), kv.get("k"), kv.get("N")) != (t, v, k, N):
        return None
    return kv


def use_kept(cl, kv, ctx):
    """the outcome of verify_array, from a kept verdict"""
    for x in ("screen", "uncovered", "counted", "constant_rows", "constant_rows_why"):
        cl[x] = kv.get(x)
    cl["seconds"].update(kv.get("seconds") or {})
    cl["predicted_seconds"] = predict_verify_seconds(cl["N"], cl["t"], cl["v"], cl["k"], ctx["threads"])
    cl["notes_out"].extend(kv.get("notes") or [])
    cl["notes_out"].append("checked in its own job after the merge (submission-check.yml%s); not checked again here"
                           % (", run %s" % ctx["kept_run"] if ctx.get("kept_run") else ""))
    if kv.get("outcome") == "fail":
        raise ClaimError(kv.get("reason") or "the kept check failed")
    if kv.get("status") not in ("verified", "screened"):
        raise ClaimError("the kept check has status %r" % kv.get("status"))
    cl["status"] = kv["status"]


def write_kept(path, slug, claims):
    arrays = {}
    for c in claims:
        if c.get("verdict") and c.get("sha256"):
            arrays[c["sha256"]] = c["verdict"]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(dict(format=KEPT_FORMAT, slug=slug, arrays=arrays,
                       lines={c["sha256"]: c["line"] for c in claims if c.get("verdict") and c.get("sha256")}),
                  f, indent=1, sort_keys=True)
        f.write("\n")
    return arrays


def verify_array(cl, ctx, deadline, rows, text, sha, t, v, k, N):
    """ca_verify (full or screen) and the constant rows count of one claim; fills cl["status"] and its kin.
    With ctx["verify_only"] (the check job) the verdict is recorded in cl["verdict"] to be kept; an array too
    slow for the budget is left to its sharded exact check (status "sharded"). With ctx["require_kept"] (the save
    step) an array without a kept verdict is not checked here: it waits (status "waiting")."""
    slow0 = sharded_after_merge(N, t, v, k, ctx["threads"], ctx["budget"]) or bool(cl.get("overflow"))
    if ctx.get("verify_only") and slow0:
        cl["status"] = "sharded"
        cl["notes_out"].append("too slow for the budget per array: checked exactly in shards by certificate-check.yml")
        return
    if ctx.get("require_kept") and not slow0:
        cl["status"] = "waiting"
        cl["notes_out"].append("no kept check of this array yet (submission-check.yml); the submission waits, "
                               "nothing is added and nothing rejected")
        return
    n0 = len(cl["notes_out"])
    try:
        with tempfile.TemporaryDirectory(prefix="casub-") as tmp:
            canon_path = os.path.join(tmp, "canon.txt")
            with open(canon_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            budget = ctx["budget"]
            wild = any(None in row for row in rows)
            slow = sharded_after_merge(N, t, v, k, ctx["threads"], budget) or bool(cl.get("overflow"))
            mode, why = full_or_screen(N, t, v, k, ctx["threads"], budget, ctx["window"],
                                       ctx["threshold"], wild)
            if cl.get("overflow") and not ctx.get("apply"):
                # past the checking time of one submission (overflow_indices): not checked here, and not
                # a failure; after the merge it is checked exactly in shards, and enters only if that passes
                cl["status"] = "deferred"
                cl["notes_out"].append(
                    "the arrays of this submission together need more than %d minutes of checking; this one "
                    "and those after it are checked exactly in shards by certificate-check.yml after the "
                    "merge, and enter the table only if that check passes" % int(BATCH_MINUTES))
                mode = "none"
            if slow and ctx.get("apply"):
                # on main a claim too slow for the budget is decided by its sharded exact check
                # (certificate-check.yml), as for a deposit; a claim the shards could not take is screened
                ex = ctx.get("exact")
                if ex is None:
                    cl["status"] = "waiting"
                    cl["notes_out"].append("checked exactly in shards by certificate-check.yml; no result of it "
                                           "yet, so the submission waits (nothing is added, nothing rejected)")
                    mode = "none"
                elif sha in ex:
                    outcome, how = ex[sha]
                    if outcome == "failed":
                        raise ClaimError(how)
                    if outcome != "verified":
                        raise ClaimError("the sharded exact check did not complete (%s); start "
                                         "certificate-check.yml for this submission again" % how)
                    cl["status"] = "verified"
                    cl["sharded"] = how
                    cl["notes_out"].append("sharded exact check on main: " + how)
                    mode = "none"
            cl["predicted_seconds"] = predict_verify_seconds(N, t, v, k, ctx["threads"], wild)
            if mode == "screen":
                cl["notes_out"].append(why)
            if mode == "full":
                left = deadline() - time.monotonic()
                if left <= 0:
                    raise ClaimError("not checked: total time budget exhausted")
                r = run_ca_verify(ctx["ca_verify"], canon_path, t, v,
                                  ctx["threads"], min(budget, left))
                cl["seconds"]["verify"] = r["seconds"]
                cl["counted"] = r["stderr"].startswith("ca_verify stopped")
                if r["outcome"] == "verified":
                    cl["status"] = "verified"
                elif r["outcome"] == "gaps":
                    if r["missing"]:
                        cols, tup = r["missing"][0]
                        cl["uncovered"] = dict(columns=cols, tuple=tup)
                    raise ClaimError("NOT A COVERING ARRAY at strength %d: %s"
                                     % (t, r["summary"].replace(
                                         "NOT A COVERING ARRAY: ", "")))
                elif r["outcome"] == "error":
                    raise ClaimError("ca_verify error: %s" % (r["stderr"] or r["summary"]))
                else:
                    if k <= ctx["window"]:
                        if not (slow and not ctx.get("apply")):
                            raise ClaimError("full verification did not finish within "
                                             "%s and the array is too narrow to "
                                             "screen" % fmt_secs(min(budget, left)))
                        # too slow to check here and too narrow to screen, and not a failure: after
                        # the merge it is checked exactly in shards (certificate-check.yml), and it
                        # enters only if that check passes
                        cl["status"] = "deferred"
                        cl["notes_out"].append(
                            "the full check did not finish in the budget and the array is too narrow to "
                            "screen; after the merge it is checked exactly in shards by "
                            "certificate-check.yml, and it enters the table only if that check passes")
                    else:
                        cl["notes_out"].append("full verification did not finish "
                                               "within %s; fell back to the screen"
                                               % fmt_secs(min(budget, left)))
                        mode = "screen"
            if mode == "screen":
                wins = screen_windows(k, sha, ctx["windows"], ctx["window"])
                screen_start = time.monotonic()
                stop_at = min(screen_start + budget, deadline())
                sub_path = os.path.join(tmp, "window.txt")
                for wi, cols in enumerate(wins, 1):
                    left = stop_at - time.monotonic()
                    if left <= 0:
                        if slow and not ctx.get("apply"):
                            cl["status"] = "deferred"
                            cl["notes_out"].append(
                                "the screen did not finish in the budget (%d of %d windows); after the merge "
                                "this array is checked exactly in shards by certificate-check.yml, and it "
                                "enters the table only if that check passes" % (wi - 1, len(wins)))
                            break
                        raise ClaimError("screen did not finish: %d of %d windows "
                                         "done when the budget ran out"
                                         % (wi - 1, len(wins)))
                    with open(sub_path, "w", encoding="utf-8", newline="\n") as f:
                        for row in rows:
                            f.write(" ".join("NA" if row[c] is None else str(row[c])
                                             for c in cols) + "\n")
                    r = run_ca_verify(ctx["ca_verify"], sub_path, t, v,
                                      ctx["threads"], left)
                    if r["outcome"] == "gaps":
                        if r["missing"]:
                            wc, tup = r["missing"][0]
                            cl["uncovered"] = dict(columns=[cols[c] for c in wc],
                                                   tuple=tup)
                        raise ClaimError("NOT A COVERING ARRAY at strength %d: screen "
                                         "window %d of %d has gaps: %s"
                                         % (t, wi, len(wins), r["summary"].replace(
                                             "NOT A COVERING ARRAY: ", "")))
                    if r["outcome"] == "error":
                        raise ClaimError("ca_verify error in screen window %d: %s"
                                         % (wi, r["stderr"] or r["summary"]))
                    if r["outcome"] == "timeout":
                        if slow and not ctx.get("apply"):
                            # too slow to screen here, and not a failure: after the merge it is
                            # checked exactly in shards (certificate-check.yml) before it enters
                            cl["status"] = "deferred"
                            cl["notes_out"].append(
                                "the screen did not finish in the budget (window %d of %d); after the merge "
                                "this array is checked exactly in shards by certificate-check.yml, and it "
                                "enters the table only if that check passes" % (wi, len(wins)))
                            break
                        raise ClaimError("screen did not finish: window %d of %d "
                                         "ran out of budget" % (wi, len(wins)))
                cl["seconds"]["screen"] = time.monotonic() - screen_start
                if cl["status"] != "deferred":
                    cl["status"] = "screened"
                cl["screen"] = dict(windows=len(wins), width=ctx["window"],
                                    seed=sha[:16])
            # a property of the array for its use as an ingredient: the
            # largest number of rows that symbol permutations make constant
            cr_start = time.monotonic()
            cr_budget = min(ctx["constant_rows_budget"], deadline() - time.monotonic())
            cl["constant_rows"] = (run_constant_rows(ctx["constant_rows"], canon_path, v,
                                                     cr_budget) if cr_budget > 1 else None)
            cl["constant_rows_why"] = ("no constant_rows program (no C compiler?)"
                                       if ctx["constant_rows"] is None else
                                       "over the time or memory budget" if cl["constant_rows"] is None
                                       else "")
            cl["seconds"]["constant_rows"] = time.monotonic() - cr_start
    except ClaimError as e:
        if ctx.get("verify_only"):
            if keepable_failure(str(e)):
                cl["verdict"] = verdict_of(cl, t, v, k, N, "fail", str(e), cl["notes_out"][n0:])
            else:
                cl["unkept_failure"] = True
        raise
    if ctx.get("verify_only") and cl["status"] in ("verified", "screened") and not cl.get("sharded"):
        cl["verdict"] = verdict_of(cl, t, v, k, N, "pass", "", cl["notes_out"][n0:])


def check_claim(cl, ctx, deadline):
    """Fill cl (a dict) with the outcome of checking one claim."""
    sub = ctx["subdir"]
    raw = cl["raw"]
    cl.update(passed=False, status="failed", comparison=None, reasons=[],
              notes_out=[], uncovered=None, seconds={}, sha256=None,
              constant_rows=None)
    t0 = time.monotonic()
    try:
        for fld in ("file", "source_detail", "credit"):
            if not (raw.get(fld) or "").strip():
                raise ClaimError("claims.csv field %s is empty" % fld)
        p = provenance.construction_problem(raw.get("construction"))
        if p:
            raise ClaimError("claims.csv field " + p)
        p = provenance.credit_problem(raw.get("credit"))
        if p:
            raise ClaimError("claims.csv field " + p)
        p = provenance.tj_text_problem(raw)
        if p:
            raise ClaimError(p)
        for fld in CLAIMS_HEADER:
            if any(ch in (raw.get(fld) or "") for ch in "\r\n"):
                raise ClaimError("claims.csv field %s contains a line break" % fld)
        if "builds_on" in raw:
            norm, errs, warns, links = builds_on.check(
                raw["builds_on"], raw["construction"], ctx["references"], rows=ctx.get("table_rows"),
                text=" ".join(raw.get(f) or "" for f in ("construction", "source_detail", "notes")),
                me=(raw.get("N"), raw.get("t"), raw.get("k"), raw.get("v")), slug=ctx.get("slug"),
                credit=raw.get("credit"), root=REPO)
            hard = [e for e in errs if not isinstance(e, builds_on.Unknown)]
            if hard:
                sug = builds_on.suggest(raw["construction"], ctx["references"])
                raise ClaimError("builds_on: %s%s" % ("; ".join(hard),
                                 (" (suggested from the construction text: %s)" % ";".join(sug))
                                 if sug else ""))
            if errs:
                # not a failure: people write the method in words; the maintainer picks the ids
                # and puts them in claims.csv before the merge (--apply refuses until then)
                cl["builds_on_pending"] = True
                sug = builds_on.suggest(raw["construction"], ctx["references"])
                cl["notes_out"].append("builds_on: %s; the maintainer fills in the ids before the merge%s"
                                       % ("; ".join(errs), (" (suggested from the construction text: %s)"
                                                            % ";".join(sug)) if sug else ""))
            cl["builds_on"] = norm
            cl["builds_on_ids"] = [x for x in norm.split(";") if x in ctx["references"]]
            cl["builds_on_new"] = links
            for w in warns:
                cl["notes_out"].append("builds_on: " + w)
            if links:
                cl["notes_out"].append("builds_on names a new method (%s); the maintainer "
                                       "confirms it before the merge" % ", ".join(links))
        else:
            cl["builds_on"] = ""
            cl["notes_out"].append("builds_on: not given (submission opened before the field "
                                   "existed); the maintainer fills it in; suggested from the "
                                   "construction text: %s"
                                   % (";".join(builds_on.suggest(raw["construction"],
                                                                 ctx["references"])) or "none"))
        t = int_field(raw, "t", 1, 31)
        v = int_field(raw, "v", 2, CA_VERIFY_MAX_V)
        k = int_field(raw, "k", 1)
        N = int_field(raw, "N", 1)
        cl.update(t=t, v=v, k=k, N=N)
        p = scope_problem(t, v, k)
        if p:
            raise ClaimError(p)
        if t > k:
            raise ClaimError("strength t=%d exceeds k=%d" % (t, k))
        if v ** t > (1 << 40) or v ** (t - 1) > CA_VERIFY_MAX_VT1:
            raise ClaimError("v^t is too large for ca_verify (it needs v^t <= 2^40 and "
                             "v^(t-1) <= 2^26)")
        fname = raw["file"].strip()
        if not SAFE_NAME.match(fname) or fname == "claims.csv":
            raise ClaimError("file name %r is not a plain file name in the "
                             "submission directory" % fname)
        path = os.path.join(sub, fname)
        if os.path.islink(path) or not os.path.isfile(path):
            raise ClaimError("array file %s is missing (or is not a regular file)"
                             % fname)

        for a_ in cl.get("adjusted", []):
            cl["notes_out"].append("adjusted automatically: " + a_)
        # parse, shape, canonical form, hash
        adjusted = []
        rows, shifted = parse_array(path, v, adjusted)
        for a in adjusted:
            cl["notes_out"].append("adjusted automatically: " + a)
        nrow, ncol = len(rows), len(rows[0])
        if nrow != N or ncol != k:
            raise ClaimError("dimension mismatch: the file has %d rows x %d "
                             "columns, the claim says N=%d, k=%d"
                             % (nrow, ncol, N, k))
        if shifted:
            cl["notes_out"].append("symbols read as 1..v and shifted to 0-based")
        text = canon_serialize(rows)
        sha = sha256_text(text)
        cl["sha256"] = sha
        cl["canon_text"] = text

        # duplicates
        if sha in ctx["manifest_sha"]:
            raise ClaimError("duplicate: this array is already in the table as "
                             "table/arrays/%s (sha256 %s)"
                             % (ctx["manifest_sha"][sha], sha))
        if sha in ctx["table_sha"]:
            r = ctx["table_sha"][sha]
            raise ClaimError("duplicate: this array is already recorded in "
                             "ca_table.csv (t=%s v=%s k=%s N=%s, %s, sha256 %s)"
                             % (r["t"], r["v"], r["k"], r["N"], r["source_detail"], sha))
        if sha in ctx["seen_sha"]:
            raise ClaimError("duplicate: same array as %s in this submission"
                             % ctx["seen_sha"][sha])
        ctx["seen_sha"][sha] = fname

        # disguised copies: same array with rows, columns or symbols permuted
        found, checked = similar_known(rows, v, ctx)
        cl["similar"] = found
        cl["similar_checked"] = checked
        tj = [x for x in found if x.startswith("withdrawn array ")]
        if tj:
            raise ClaimError("this array is the same as a withdrawn array up to row, column and "
                             "symbol permutations (%s). Withdrawn arrays can't be submitted or used as "
                             "a start or an ingredient (submissions/README.md, rule 6). %s"
                             % ("; ".join(tj), replacement_text(ctx["manifest"], t, v, k, len(rows))))

        # table comparison (done before verification so the report has it
        # even when verification fails)
        prev, prev_row = best_known(ctx["table_rows"], t, v, k)
        cl["previous_best"] = prev
        cl["previous_row"] = prev_row
        if prev is None:
            cl["comparison"] = "exceeds_table"
            cl["notes_out"].append("no previous entry for t=%d, v=%d at k>=%d"
                                   % (t, v, k))
        elif N < prev:
            cl["comparison"] = "exceeds_table"
        elif N == prev:
            cl["comparison"] = "equals_best"
        else:
            cl["comparison"] = "above_table"
            cl["notes_out"].append("verified size is above the current best "
                                   "%d, recorded but not an improvement" % prev)
        # past the baseline's column range, a new counted value above a published size rule at k' >= k
        # (CONVENTIONS.md section 6, version 1.4): a flag for the maintainer, never a failure
        cl["above_rule"] = above_rule_flag(ctx, t, v, k, N) if cl["comparison"] == "exceeds_table" else None

        # verification: by the verdict kept from this submission's own check job (submission-check.yml, since
        # 2026-12-09), or here. The verdict depends only on the array, so it is not checked again; everything
        # above (duplicates, withdrawn arrays, comparison, builds_on) depends on the table and is decided again.
        kv = kept_verdict(ctx, sha, t, v, k, N)
        if kv is not None:
            use_kept(cl, kv, ctx)
        else:
            verify_array(cl, ctx, deadline, rows, text, sha, t, v, k, N)
        cl["passed"] = True
    except ClaimError as e:
        cl["reasons"].append(str(e))
    except (UnicodeDecodeError, ValueError) as e:
        cl["reasons"].append("could not read the array: %s" % e)
    cl["seconds"]["total"] = time.monotonic() - t0
    return cl


# ---------------------------------------------------------------------------
# Constant rows (tools/constant_rows_fast.c: the count of cafast::maxconstant_c)
# ---------------------------------------------------------------------------

def constant_rows_binary():
    """Path of the constant_rows_fast program, built from tools/constant_rows_fast.c
    next to it if it is missing or older than the source. None if no C
    compiler is available."""
    src = os.path.join(REPO, "tools", "constant_rows_fast.c")
    exe = os.path.join(REPO, "tools", "constant_rows_fast")
    if not os.path.isfile(src):
        return None
    if (not os.path.isfile(exe) or os.path.getmtime(exe) < os.path.getmtime(src)):
        cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
        if cc is None:
            return None
        p = subprocess.run([cc, "-O2", "-o", exe, src], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, universal_newlines=True)
        if p.returncode != 0:
            return None
    return exe if os.access(exe, os.X_OK) else None


CONSTANT_ROWS_MAX_BYTES = 2 * 1024 ** 3   # memory limit of the constant_rows program


def _limit_memory():
    """Run in the child before exec: cap its address space, so that a large
    array makes constant_rows fail cleanly instead of exhausting the
    machine's memory (on the GitHub runner that kills the whole job)."""
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (CONSTANT_ROWS_MAX_BYTES, CONSTANT_ROWS_MAX_BYTES))
    except (ImportError, ValueError, OSError):
        pass


def run_constant_rows(exe, path, v, timeout):
    """Returns the number of rows that can be made constant, or None when
    the program is unavailable, fails (for example at its memory limit,
    CONSTANT_ROWS_MAX_BYTES), or does not finish its search in the time budget
    (it then knows only a lower bound). Until 2026-12-08 this was tools/constant_rows.c, which
    on many arrays used up the 10 minutes it had and gave nothing, where constant_rows_fast
    finishes in a second: the check of a submission took hours, nearly all of them here."""
    if exe is None:
        return None
    try:
        p = subprocess.run([exe, path, str(v), "%.0f" % max(1.0, timeout)], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, universal_newlines=True,
                           timeout=max(1.0, timeout) + 30.0, preexec_fn=_limit_memory)
    except subprocess.TimeoutExpired:
        return None
    m = re.match(r"constant_rows (\d+) of .*, basis exact$", p.stdout.split("\n", 1)[0])
    return int(m.group(1)) if (p.returncode == 0 and m) else None


# ---------------------------------------------------------------------------
# Rows to append
# ---------------------------------------------------------------------------

def canonical_name(cl, taken):
    """CA_N_t_k_v.txt, or CA_N_t_k_v_<8 hex>.txt when the plain name is
    already used by a different array (table/README.md convention)."""
    base = "CA_%d_%d_%d_%d" % (cl["N"], cl["t"], cl["k"], cl["v"])
    name = base + ".txt"
    for n in (name, name + ".gz"):
        if n in taken and taken[n] != cl["sha256"]:
            name = "%s_%s.txt" % (base, cl["sha256"][:8])
    if len(cl["canon_text"].encode("utf-8")) > GZIP_ABOVE:
        name += ".gz"
    return name


def write_array(path, text):
    """plain text, or gzip (header time 0) for a .gz name"""
    if path.endswith(".gz"):
        with open(path, "wb") as raw:
            with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=9) as g:
                g.write(text.encode("utf-8"))
    else:
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


def previous_text(cl):
    if cl["previous_best"] is None:
        return "no previous entry for these parameters"
    r = cl["previous_row"]
    src = "%s %s" % (r["tier"], r["source_id"])
    if r.get("snapshot_id"):
        src += " " + r["snapshot_id"]
    if r.get("source_detail"):
        src += ": " + r["source_detail"]
    return "previous best %d (row k=%s, %s)" % (cl["previous_best"], r["k"], src)


def table_notes(cl, ctx):
    raw = cl["raw"]
    parts = ["credit: " + raw["credit"].strip()]
    if cl["comparison"] == "exceeds_table":
        parts.append("exceeds table: " + previous_text(cl))
    elif cl["comparison"] == "equals_best":
        parts.append("equals table: " + previous_text(cl))
    else:
        parts.append("above table best, not an improvement: " + previous_text(cl))
    if cl["status"] == "screened":
        s = cl["screen"]
        parts.append("SCREENED, not exhaustively verified: %d random windows of "
                     "%d columns verified in full, seed %s"
                     % (s["windows"], s["width"], s["seed"]))
    parts.append("submission " + ctx["slug"])
    if (raw.get("notes") or "").strip():
        parts.append(raw["notes"].strip())
    return "; ".join(parts)


EXTERNAL_HEADER = ["sha256", "t", "v", "k", "N", "bytes", "location", "status", "source_detail", "verify_stamp"]


def kept_in_submission(cl, ctx):
    """The location of the array in its own submission folder at the commit being entered, for an array above
    GZIP_ABOVE, or None. Such an array is listed in table/EXTERNAL.csv with that location instead of being stored a
    second time, compressed, in table/arrays: git keeps the submission's file for good, and these second copies are
    what filled the store (four times between 2026-11-01 and 2026-12-08). Only when the file, read the way
    tools/external_array.py reads a deposit, gives exactly the checked array; a file that needed adjusting is stored
    as before. ctx["raw_base"] (--raw-base) is the web address of the repository's files at that commit."""
    if not ctx.get("raw_base") or len(cl["canon_text"].encode("utf-8")) <= GZIP_ABOVE:
        return None
    import external_array as ea
    fname = cl["raw"]["file"].strip()
    location = "%s/submissions/%s/%s" % (ctx["raw_base"].rstrip("/"), ctx["slug"], fname)
    try:
        ea.check_location(location)
        with tempfile.TemporaryDirectory(prefix="casub-") as tmp:
            N, k, sha, _ = ea.canonicalize_stream(os.path.join(ctx["subdir"], fname), cl["v"],
                                                  os.path.join(tmp, "canon.txt"))
    except (ea.ExtError, ClaimError, OSError, ValueError):
        return None
    return location if (N, k, sha) == (cl["N"], cl["k"], cl["sha256"]) else None


def constant_rows_line(cl):
    """the line of table/constant_rows.csv for an array without a MANIFEST line (its count and the rows that
    show it, tools/constant_rows_table.py), or None"""
    if cl["status"] != "verified" or cl.get("constant_rows") is None:
        return None
    with tempfile.TemporaryDirectory(prefix="casub-") as tmp:
        path = os.path.join(tmp, "canon.txt")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(cl["canon_text"])
        p = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "constant_rows_table.py"), "count", path, str(cl["v"]),
                            cl["sha256"], "--seconds", "60"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           universal_newlines=True)
    line = next(csv.reader(p.stdout.strip().splitlines()[-1:]), [])
    return line if p.returncode == 0 and len(line) == 6 and line[1].isdigit() and int(line[1]) >= 1 else None


def append_external(table_dir, external):
    """the EXTERNAL.csv lines of kept_in_submission, and their constant-row counts"""
    path = os.path.join(table_dir, "EXTERNAL.csv")
    if not os.path.isfile(path):
        with open(path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f, lineterminator="\n").writerow(EXTERNAL_HEADER)
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows(x["row"] for x in external)
    append_text(path, buf.getvalue(), "\n")
    path = os.path.join(table_dir, "constant_rows.csv")
    if not os.path.isfile(path):
        return
    with open(path, newline="", encoding="utf-8") as f:
        recs = list(csv.reader(f))
    have = {r[0] for r in recs}
    new = [x["constant_rows"] for x in external if x["constant_rows"] and x["constant_rows"][0] not in have]
    if new:
        with open(path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f, lineterminator="\n").writerows(recs[:1] + sorted(recs[1:] + new))


def build_rows(claims, ctx):
    taken = dict(ctx["taken_names"])
    table_rows, manifest_rows, files, external = [], [], [], []
    for cl in claims:
        location = kept_in_submission(cl, ctx)
        if location:
            stamp = claim_stamp(cl, ctx["stamp"])
            cl["location"] = location
            table_rows.append([cl["t"], cl["v"], cl["k"], cl["N"],
                               "VERIFIED" if cl["status"] == "verified" else "SCREENED", SOURCE_ID,
                               cl["raw"]["source_detail"].strip(), ctx["snapshot_id"], cl["sha256"], stamp,
                               ctx["date"], table_notes(cl, ctx), "", "", cl["raw"]["construction"].strip(),
                               cl.get("builds_on", ""), ""])
            external.append(dict(
                row=[cl["sha256"], cl["t"], cl["v"], cl["k"], cl["N"], len(cl["canon_text"].encode("utf-8")), location,
                     "verified" if cl["status"] == "verified" else "screened", cl["raw"]["source_detail"].strip(), stamp],
                constant_rows=constant_rows_line(cl)))
            continue
        name = canonical_name(cl, taken)
        taken[name] = cl["sha256"]
        cl["canonical_name"] = name
        tier = "VERIFIED" if cl["status"] == "verified" else "SCREENED"
        stamp = claim_stamp(cl, ctx["stamp"])
        table_rows.append([cl["t"], cl["v"], cl["k"], cl["N"], tier, SOURCE_ID,
                           cl["raw"]["source_detail"].strip(), ctx["snapshot_id"],
                           cl["sha256"], stamp, ctx["date"],
                           table_notes(cl, ctx), "", "",
                           cl["raw"]["construction"].strip(), cl.get("builds_on", ""), ""])
        if cl["status"] == "screened":
            mstatus = "screened"
        else:
            mstatus = {"exceeds_table": "exceeds_snapshot",
                       "equals_best": "equals_best",
                       "above_table": "above_best"}[cl["comparison"]]
        manifest_rows.append([name, cl["t"], cl["v"], cl["k"], cl["N"], mstatus,
                              cl["sha256"], SOURCE_ID,
                              cl["raw"]["source_detail"].strip(), stamp,
                              cl.get("constant_rows") if cl.get("constant_rows") is not None else "", mstatus])
        files.append((name, cl["canon_text"]))
    return table_rows, manifest_rows, files, external


def table_csv_text(rows):
    """ca_table.csv style: minimal quoting, CRLF line endings."""
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\r\n").writerows(rows)
    return buf.getvalue()


def manifest_csv_text(rows):
    """MANIFEST.csv style (R write.csv): strings quoted, numbers bare, LF."""
    out = []
    for r in rows:
        cells = []
        for x in r:
            if isinstance(x, int):
                cells.append(str(x))
            else:
                cells.append('"' + str(x).replace('"', '""') + '"')
        out.append(",".join(cells) + "\n")
    return "".join(out)


def append_text(path, text, eol):
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        last = b""
        if size:
            f.seek(-1, 2)
            last = f.read(1)
    with open(path, "a", encoding="utf-8", newline="") as f:
        if size and last != b"\n":
            f.write(eol)
        f.write(text)


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def md_cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def render_report(claims, ctx, all_pass, elapsed):
    L = []
    L.append("## Covering array submission check: `%s`" % ctx["slug"])
    L.append("")
    n_pass = sum(1 for c in claims if c["passed"])
    if all_pass:
        n_flag = sum(1 for c in claims if c.get("above_rule"))
        L.append("**Result: PASS.** %d of %d claims passed.%s" % (len(claims), len(claims),
                 " %d claim%s flagged: above a published size rule; the maintainer decides %s (CONVENTIONS.md "
                 "section 6)." % (n_flag, "" if n_flag == 1 else "s", "it" if n_flag == 1 else "each one")
                 if n_flag else ""))
    else:
        L.append("**Result: FAIL.** %d of %d claims passed; nothing is applied "
                 "to the table until every claim passes." % (n_pass, len(claims)))
    L.append("")
    L.append("Checked %s with `ca_verify` (%s), %d threads, budget %s per array, "
             "full check when its predicted time is at most %d percent of that%s, "
             "otherwise a screen of %d windows x %d columns. Total time %s."
             % (ctx["date"], ctx["stamp"], ctx["threads"], fmt_secs(ctx["budget"]),
                round(100 * FULL_FRACTION),
                (" and C(k,t) times v^t is at most %.3g" % ctx["threshold"])
                if ctx["threshold"] and ctx["threshold"] > 0 else "",
                ctx["windows"], ctx["window"], fmt_secs(elapsed)))
    L.append("")
    L.append("| # | file | t | v | k | N | result | status | vs table | previous best | time |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|")
    for i, c in enumerate(claims, 1):
        L.append("| %d | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            i, md_cell(c["raw"].get("file", "")), c.get("t", "?"), c.get("v", "?"),
            c.get("k", "?"), c.get("N", "?"), "PASS" if c["passed"] else "FAIL",
            c["status"], (c["comparison"] or "") + (", **above a size rule**" if c.get("above_rule") else ""),
            "" if c.get("previous_best") is None
            else c["previous_best"], fmt_secs(c["seconds"].get("total", 0))))
    L.append("")
    L.append("### Details")
    L.append("")
    for i, c in enumerate(claims, 1):
        L.append("**%d. %s** (%s)" % (i, md_cell(c["raw"].get("file", "")),
                                      "PASS" if c["passed"] else "FAIL"))
        L.append("")
        if c.get("sha256"):
            L.append("- sha256 (canonical form): `%s`" % c["sha256"])
        if (c["raw"].get("construction") or "").strip():
            L.append("- construction: %s" % md_cell(c["raw"]["construction"].strip()))
        if c.get("builds_on"):
            L.append("- builds on: %s" % md_cell(c["builds_on"]))
        for r in c["reasons"]:
            L.append("- **%s**" % md_cell(r))
        if c["uncovered"]:
            L.append("- uncovered: columns (%s) with values (%s), columns "
                     "numbered from 0 in the submitted file, values 0-based"
                     % (",".join(map(str, c["uncovered"]["columns"])),
                        ",".join(map(str, c["uncovered"]["tuple"]))))
        if c["status"] == "verified":
            L.append("- verified exhaustively at strength %d in %s"
                     % (c["t"], fmt_secs(c["seconds"].get("verify", 0))))
        if c.get("constant_rows") is not None:
            L.append("- constant rows: %d of %d can be made constant by permuting "
                     "symbols within columns (computed in %s)"
                     % (c["constant_rows"], c["v"], fmt_secs(c["seconds"].get("constant_rows", 0))))
        elif c["passed"]:
            L.append("- constant rows: not computed (%s)" % c.get("constant_rows_why", "unknown"))
        if c["status"] == "screened":
            L.append("- screened, not exhaustively verified: %d random windows of "
                     "%d columns each verified in full at strength %d in %s "
                     "(window seed %s, from the hash)"
                     % (c["screen"]["windows"], c["screen"]["width"], c["t"],
                        fmt_secs(c["seconds"].get("screen", 0)), c["screen"]["seed"]))
        if c.get("previous_best") is not None or c["comparison"]:
            L.append("- table: %s; %s" % (c["comparison"] or "not compared",
                                          md_cell(previous_text(c)) if "previous_best" in c
                                          else "not looked up"))
        if c.get("above_rule"):
            L.append("- **%s**, flagged for the maintainer %s" % tuple(md_cell(x) for x in above_rule_text(c)))
        if c.get("frame_effect"):
            L.append("- frame: %s" % md_cell(frame_effect_text(c)))
        if c.get("similar_checked"):
            if c.get("similar"):
                L.append("- **similarity: flagged for the maintainer.** Same structure, up to "
                         "reordering rows and columns and renaming symbols, as %s. This may be "
                         "an independent rediscovery (small optimal arrays are often unique); "
                         "the maintainer decides." % md_cell("; ".join(c["similar"])))
            else:
                L.append("- similarity: no match (%s)" % c["similar_checked"])
        if c.get("comparison"):
            L.append("- prior work to cite: %s" % md_cell("; ".join(cite_text(c, ctx))))
        for n in c["notes_out"]:
            L.append("- note: %s" % md_cell(n))
        if c.get("canonical_name"):
            L.append("- recorded as `table/arrays/%s`" % c["canonical_name"])
        elif c.get("location"):
            L.append("- recorded in `table/EXTERNAL.csv`, read from this submission's own file")
        L.append("")
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def git_short_sha():
    try:
        p = subprocess.run(["git", "-C", REPO, "rev-parse", "--short", "HEAD"],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           universal_newlines=True, timeout=10)
        s = p.stdout.strip()
        return s if p.returncode == 0 and s else "tools"
    except (OSError, subprocess.SubprocessError):
        return "tools"


def machine_tag():
    if os.environ.get("GITHUB_ACTIONS") == "true":
        return "github-actions"
    return "%s-%s" % (platform.system(), platform.machine())


def selftest(table_dir):
    """Re-hash every file in table/arrays and compare with MANIFEST.csv."""
    _, manifest = load_table(table_dir)
    by_file = {m["file"]: m for m in manifest}
    adir = os.path.join(table_dir, "arrays")
    bad = 0
    names = sorted(os.listdir(adir))
    for name in names:
        m = by_file.get(name)
        if m is None:
            print("NO MANIFEST ROW  %s" % name)
            bad += 1
            continue
        if name.endswith(".gz"):
            # a stored compressed file (table/README.md, arrays/): the hash of its
            # decompressed bytes must equal the MANIFEST hash, which is the hash
            # of the canonical text, so the file decompresses to the canonical
            # text itself; it is hashed in chunks, not parsed, to keep memory low
            h = hashlib.sha256()
            with gzip.open(os.path.join(adir, name), "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            sha = raw_sha = h.hexdigest()
        else:
            _, _, sha = canonical_of_file(os.path.join(adir, name), int(m["v"]))
            with open(os.path.join(adir, name), "rb") as f:
                raw_sha = hashlib.sha256(f.read()).hexdigest()
        ok = sha == m["sha256"] and raw_sha == m["sha256"]
        print("%s  %s  %s" % ("OK      " if ok else "MISMATCH", name, sha))
        bad += not ok
    print("%d files checked, %d problems (%d MANIFEST rows in total)"
          % (len(names), bad, len(manifest)))
    return 1 if bad else 0


def certificate_light(sub, a, out):
    """The pull request check of certificates.csv (tools/check_certificates.py --light): returns
    (passed, report text). Nothing exact is run here."""
    import contextlib
    import check_certificates
    cout = os.path.join(out, "certificates")
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc = check_certificates.main([sub, "--light", "--table-dir", a.table_dir, "--out", cout,
                                          "--threads", str(max(1, min(64, a.threads)))])
    except SystemExit as e:
        return False, "## Certificate check\n\n**Result: FAIL.** %s\n" % md_cell(e)
    try:
        with open(os.path.join(cout, "report.md"), encoding="utf-8") as f:
            return rc == 0, f.read()
    except OSError:
        return False, "## Certificate check\n\n**Result: FAIL.** the check stopped without a report\n"


def route_light(module, sub, a, out, name):
    """The pull request check of upgrade.csv (tools/check_upgrades.py --light) or constructions.csv
    (tools/check_constructions.py --light): returns (passed, report text). Like certificate_light,
    a report only; the rows are entered on main with the tools of main."""
    import contextlib
    import importlib
    mod = importlib.import_module(module)
    rout = os.path.join(out, name)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            args = [sub, "--light", "--table-dir", a.table_dir, "--out", rout,
                    "--threads", str(max(1, min(64, a.threads)))]
            if module == "check_constructions":
                args += ["--ca-verify", a.ca_verify]      # the same verifier as the claims route
            rc = mod.main(args)
    except SystemExit as e:
        return False, "## %s\n\n**Result: FAIL.** %s\n" % (name, md_cell(e))
    try:
        with open(os.path.join(rout, "report.md"), encoding="utf-8") as f:
            return rc == 0, f.read()
    except OSError:
        return False, "## %s\n\n**Result: FAIL.** the check stopped without a report\n" % name


def credit_section(sub, slug, ctx, online=True, claims=()):
    """The "Credit check" section of the report (tools/credit_check.py): flags for the
    maintainer's review of credit, over every row of claims.csv, certificates.csv,
    external.csv and constructions.csv, and a claim above a published size rule (claims, from
    check_claim). Flags never change the result; a failure of the
    credit check itself is reported and never fails the submission."""
    extra = [("claims.csv row %d, CA(%s; %s, %s, %s) `%s`" % (c["line"] - 1, c["N"], c["t"], c["k"], c["v"],
                                                              md_cell(c["raw"].get("file", ""))),
              [("above a published size rule", md_cell(" ".join(above_rule_text(c))))])
             for c in claims if c.get("above_rule")]
    try:
        import credit_check
        refs = ctx["references"]
        ck = credit_check.Checker(refs, ctx["table_rows"], repo=REPO, slug=slug, online=online)
        per, credits = [], []
        for name in ("claims.csv", "certificates.csv", "external.csv", "constructions.csv"):
            path = os.path.join(sub, name)
            if not os.path.isfile(path) or os.path.islink(path):
                continue
            with open(path, newline="", encoding="utf-8-sig") as f:
                recs = list(csv.DictReader(f))
            for i, r in enumerate(recs, 1):
                r = {k: (v or "") for k, v in r.items() if k is not None}
                credits.append(r.get("credit", ""))
                ids, links = [], []
                if r.get("builds_on"):
                    # as entered: with the ids the check adds (builds_on.check), so a flag never asks for
                    # an id that is already being added
                    norm = builds_on.check(
                        r["builds_on"], r.get("construction", ""), refs, rows=ctx["table_rows"],
                        text=" ".join(r.get(f) or "" for f in ("construction", "source_detail", "notes")),
                        me=(r.get("N"), r.get("t"), r.get("k"), r.get("v")))[0]
                    ids, links, _ = builds_on.parse(norm, refs)
                flags = ck.claim_flags(r, ids, links)
                if flags:
                    what = r.get("file") or r.get("location") or ""
                    per.append(("%s row %d, CA(%s; %s, %s, %s)%s"
                                % (name, i, r.get("N", "?"), r.get("t", "?"), r.get("k", "?"),
                                   r.get("v", "?"), (" `%s`" % md_cell(what)) if what else ""),
                                [(k, md_cell(t)) for k, t in flags]))
        md, _ = credit_check.render(ck.submission_flags(credits), per + extra)
        return md
    except Exception as e:                     # never let the credit check break the check
        return ("### Credit check\n\nThe credit check could not run (%s: %s); the maintainer "
                "reviews the credit by hand.\n\n%s" % (type(e).__name__, md_cell(str(e)),
                                                    "".join("- %s, **%s**: %s\n" % (lab, f[0][0], f[0][1])
                                                            for lab, f in extra)))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("submission", nargs="?", help="submissions/<slug> directory")
    ap.add_argument("--table-dir", default=os.path.join(REPO, "table"))
    ap.add_argument("--ca-verify", default=os.path.join(REPO, "ca_verify"))
    ap.add_argument("--threads", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--budget-minutes", type=float, default=20.0,
                    help="wall-clock budget per array (default 20)")
    ap.add_argument("--total-budget-minutes", type=float, default=None,
                    help="wall-clock budget for the whole submission")
    ap.add_argument("--screen-threshold", type=float, default=SCREEN_THRESHOLD,
                    help="deprecated. Also screen when C(k,t)*v^t exceeds this (default 0, "
                         "off). The decision is by predicted time (FULL_FRACTION)")
    ap.add_argument("--screen-windows", type=int, default=20)
    ap.add_argument("--constant-rows-minutes", type=float, default=0.34,
                    help="time budget for the constant rows count per array "
                         "(default 0.34, 20 seconds; left empty when exceeded)")
    ap.add_argument("--screen-width", type=int, default=30)
    ap.add_argument("--out", default=None, help="output directory "
                    "(default ./check-<slug>)")
    ap.add_argument("--pr", default=None, help="pull request number, used as snapshot_id")
    ap.add_argument("--stamp-version", default=None,
                    help="version in the verify stamp (default git short sha or 'tools')")
    ap.add_argument("--date", default=None, help="entry date (default today, UTC)")
    ap.add_argument("--apply", action="store_true",
                    help="append the rows and copy the arrays into the table")
    ap.add_argument("--exact-result", metavar="DIR", default=None,
                    help="with --apply: the result of certificate-check.yml for this submission (the sharded "
                         "exact checks of the claims too slow for the budget per array); without it such a "
                         "claim waits (exit status 4)")
    ap.add_argument("--raw-base", metavar="URL", default=None,
                    help="with --apply: the web address of the repository's files at the commit being entered "
                         "(https://github.com/OWNER/REPO/raw/COMMIT). An array above 1 MiB is then read from its "
                         "submission folder (table/EXTERNAL.csv) instead of being stored again in table/arrays")
    ap.add_argument("--verify-only", action="store_true",
                    help="the check job after the merge (submission-check.yml): check the arrays as on main, write "
                         "nothing under the table directory, and keep each array's verdict (--keep-out)")
    ap.add_argument("--keep-out", metavar="FILE", default=None,
                    help="with --verify-only: write the verdicts to keep (format %s)" % KEPT_FORMAT)
    ap.add_argument("--kept", metavar="FILE", default=None,
                    help="with --apply: the verdicts kept by the check job for this submission; an array with one "
                         "is not checked again")
    ap.add_argument("--kept-run", default=None, help="the run that kept them, named in the notes")
    ap.add_argument("--require-kept", action="store_true",
                    help="with --apply: an array without a kept verdict is not checked here; the submission waits "
                         "(exit status 4)")
    ap.add_argument("--selftest", action="store_true",
                    help="re-hash table/arrays against MANIFEST.csv and exit")
    ap.add_argument("--credit-offline", action="store_true",
                    help="credit check without looking up DOI records online")
    a = ap.parse_args(argv)

    if a.selftest:
        return selftest(a.table_dir)
    if a.verify_only and (a.apply or a.kept or a.require_kept):
        ap.error("--verify-only does not go with --apply, --kept or --require-kept")
    if (a.kept or a.require_kept) and not a.apply:
        ap.error("--kept and --require-kept go with --apply")
    if not a.submission:
        ap.error("a submission directory is required")
    sub = os.path.abspath(a.submission)
    slug = os.path.basename(sub.rstrip(os.sep))
    if not SAFE_NAME.match(slug):
        print("bad submission directory name %r" % slug, file=sys.stderr)
        return 2
    if not (os.path.isfile(a.ca_verify) and os.access(a.ca_verify, os.X_OK)):
        print("ca_verify not found at %s (build: cc -O3 -pthread -o ca_verify "
              "ca_verify.c)" % a.ca_verify, file=sys.stderr)
        return 2
    out = os.path.abspath(a.out or "check-%s" % slug)
    os.makedirs(out, exist_ok=True)
    date = a.date or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    stamp = "ca_verify %s %s %s" % (a.stamp_version or git_short_sha(), date,
                                    machine_tag())
    table_rows, manifest = load_table(a.table_dir)
    adir = os.path.join(a.table_dir, "arrays")
    taken = {m["file"]: m["sha256"] for m in manifest}
    if os.path.isdir(adir):
        for name in os.listdir(adir):
            taken.setdefault(name, None)
    ctx = dict(subdir=sub, slug=slug, ca_verify=os.path.abspath(a.ca_verify),
               threads=max(1, min(64, a.threads)), budget=a.budget_minutes * 60.0,
               threshold=a.screen_threshold, windows=a.screen_windows,
               window=a.screen_width, table_rows=table_rows,
               manifest_sha={m["sha256"]: m["file"] for m in manifest},
               table_sha={r["array_sha256"]: r for r in table_rows
                          if r.get("array_sha256")},
               seen_sha={}, taken_names=taken, date=date, stamp=stamp,
               snapshot_id=("pr-%s" % a.pr) if a.pr else slug,
               constant_rows=constant_rows_binary(),
               constant_rows_budget=a.constant_rows_minutes * 60.0,
               table_dir=a.table_dir, manifest=manifest,
               withdrawn_fp=provenance.load_tj_fingerprints(a.table_dir),
               references=load_references(a.table_dir),
               apply=a.apply or a.verify_only, raw_base=a.raw_base,
               exact=load_sharded(a.exact_result, slug) if a.exact_result else None,
               verify_only=a.verify_only, require_kept=a.require_kept, kept_run=a.kept_run,
               kept=load_kept(a.kept, slug) if a.kept else None)

    start = time.monotonic()
    total = (max(0.0, a.total_budget_minutes) * 60.0
             if a.total_budget_minutes is not None else float("inf"))
    deadline = lambda: start + total  # noqa: E731

    claims = []
    problems = []
    total_bytes = (sum(os.path.getsize(os.path.join(sub, n)) for n in os.listdir(sub)
                       if os.path.isfile(os.path.join(sub, n))
                       and not os.path.islink(os.path.join(sub, n)))
                   if os.path.isdir(sub) else 0)
    if total_bytes > MAX_SUBMISSION_BYTES:
        problems.append("the submission holds %.1f MiB of files, above the %d MiB "
                        "limit per submission; split it into several pull requests "
                        "(see \"Size limits\" in submissions/README.md)"
                        % (total_bytes / 1048576.0, MAX_SUBMISSION_BYTES // 1048576))
    if not problems:
        problems += provenance.how_problems(sub, slug)
    cpath = os.path.join(sub, "claims.csv")
    # certificates (certificates.csv) get the light check of tools/check_certificates.py here: format,
    # identity, duplicates, the estimate and plan of the exact check, and a small screen; the exact
    # check runs after merge (.github/workflows/certificate-check.yml). Arrays kept in a deposit
    # (external.csv) are checked after the merge (tools/external_array.py, certificate-check.yml), not here.
    # A request to check SCREENED entries exactly (upgrade.csv, tools/check_upgrades.py) and construction
    # certificates (constructions.csv, tools/check_constructions.py) get their own light check here too.
    others = [n for n in ("certificates.csv", "external.csv", "upgrade.csv", "constructions.csv")
              if os.path.isfile(os.path.join(sub, n))]
    cert_ok, cert_text = True, ""
    # entering claims.csv on main (--apply): the folder's other files are entered by steps of their own, and may be in
    # the table already, so they are not checked again here (until 2026-12-08 they were, and failed as duplicates)
    light = [] if (a.apply or a.verify_only) and os.path.isfile(cpath) else others
    if "certificates.csv" in light and not problems:
        cert_ok, cert_text = certificate_light(sub, a, out)
    for name, module in (("upgrade.csv", "check_upgrades"), ("constructions.csv", "check_constructions")):
        if name in light and not problems:
            ok2, text2 = route_light(module, sub, a, out, name.split(".")[0])
            cert_ok = cert_ok and ok2
            cert_text = (cert_text + "\n" + text2) if cert_text else text2
    if not os.path.exists(cpath) and others and not problems:
        lines = ["## Covering array submission check: %s" % slug, ""]
        if "external.csv" in others:
            lines.append("This submission holds `external.csv`. Arrays kept in a deposit are checked after the "
                         "merge on main: in full by the table workflow (`tools/external_array.py`), or exactly in "
                         "shards by the certificate workflow when the full check is too long for one run, as "
                         "submissions/README.md describes. The result is posted here.")
            lines.append("")
        if cert_text:
            lines.append(cert_text)
        lines.append(credit_section(sub, slug, ctx, online=not a.credit_offline))
        with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        with open(os.path.join(out, "summary.json"), "w", encoding="utf-8") as f:
            json.dump(dict(slug=slug, passed=cert_ok, maintainer_check=[n for n in others if n == "external.csv"],
                           certificates="certificates.csv" in others, upgrade="upgrade.csv" in others,
                           constructions="constructions.csv" in others, claims=[]), f)
        print("\n".join(lines))
        return 0 if cert_ok else 1
    if total_bytes > MAX_SUBMISSION_BYTES:
        pass                              # refused before reading any claim
    elif os.path.islink(sub.rstrip(os.sep)) or os.path.islink(cpath):
        problems.append("the submission directory and claims.csv must not be "
                        "symbolic links")
    elif not os.path.isfile(cpath):
        if not others:
            problems.append("claims.csv is missing from submissions/%s/" % slug)
    else:
        try:
            header, body, claims_adjusted = read_claims_file(cpath, sub)
        except ClaimError as e:
            problems.append(str(e))
            header, body, claims_adjusted = [], [], []
        reader = iter(body)
        if True:
            hdr = header
            if hdr == PREV_CLAIMS_HEADER and slug not in exempt_slugs():
                problems.append("claims.csv needs the builds_on column after construction "
                                "(%s); see submissions/README.md" % ",".join(CLAIMS_HEADER))
            elif hdr == OLD_CLAIMS_HEADER:
                problems.append("claims.csv uses the header without the "
                                "construction column; add it (%s)"
                                % ",".join(CLAIMS_HEADER))
            elif hdr not in (CLAIMS_HEADER, PREV_CLAIMS_HEADER) and set(hdr) == set(CLAIMS_HEADER) - {"file"}:
                miss = [x.split(":", 1)[1] for x in claims_adjusted if x.startswith("MISSING_FILE:")]
                problems.append("claims.csv has no file column, and %s has no array file in the folder "
                                "named CA_N_t_k_v.txt; add the file, or add a file column naming each "
                                "claim's array" % (miss[0] if miss else "one of the claims"))
            elif not hdr:
                pass                            # already reported: claims.csv could not be read
            elif hdr not in (CLAIMS_HEADER, PREV_CLAIMS_HEADER):
                problems.append("claims.csv header must be exactly %s (found %s)"
                                % (",".join(CLAIMS_HEADER), ",".join(header)))
            else:
                for n, rec in enumerate(reader, 2):
                    if not any(x.strip() for x in rec):
                        continue
                    if len(rec) != len(hdr):
                        problems.append("claims.csv line %d has %d fields, "
                                        "expected %d" % (n, len(rec), len(hdr)))
                        continue
                    claims.append(dict(raw=dict(zip(hdr, rec)), line=n))
        claims_adjusted = [x for x in claims_adjusted if not x.startswith("MISSING_FILE:")]
        if claims_adjusted:
            for cl in claims:
                cl.setdefault("adjusted", []).extend(claims_adjusted)
        if not claims and not problems:
            problems.append("claims.csv has no claims")

    over = overflow_indices([claim_dims(cl["raw"]) for cl in claims], ctx["threads"], ctx["budget"])
    for i, cl in enumerate(claims):
        cl["overflow"] = i in over
    if a.apply and ctx["exact"] is None and claims and not problems and cert_ok:
        # a claim that must wait for its sharded exact check makes the whole submission wait, so that is
        # decided before its other arrays are checked (until 2026-12-08 they were all checked first, in every run)
        lines = waiting_lines(claims, ctx)
        if lines:
            report = ("## Covering array submission check: `%s`\n\nNot applied yet: claims.csv line%s %s wait%s for the "
                      "sharded exact check of certificate-check.yml. Nothing is added and nothing is rejected; the "
                      "table workflow enters the submission when that result is saved.\n"
                      % (slug, "" if len(lines) == 1 else "s", ", ".join(map(str, lines)), "s" if len(lines) == 1 else ""))
            with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as f:
                f.write(report)
            print(report)
            return 4
    for cl in claims:
        print("checking %s ..." % cl["raw"]["file"], file=sys.stderr, flush=True)
        check_claim(cl, ctx, deadline)
        print("  %s %s %s %s" % ("PASS" if cl["passed"] else "FAIL", cl["status"],
                                 cl["comparison"] or "", "; ".join(cl["reasons"])),
              file=sys.stderr, flush=True)

    all_pass = bool(claims) and not problems and all(c["passed"] for c in claims)
    frame_effect(claims, ctx)
    rows = None
    if all_pass:
        rows = build_rows(claims, ctx)
    elapsed = time.monotonic() - start
    report = render_report(claims, ctx, all_pass, elapsed)
    if claims:
        report = report.replace("### Details", credit_section(sub, slug, ctx,
                                online=not a.credit_offline, claims=claims) + "### Details", 1)
    if problems:
        # the list goes once, ahead of the per-claim details
        report = report.replace("### Details", "### Submission problems\n\n" +
                                "".join("- **%s**\n" % md_cell(p) for p in problems)
                                + "\n### Details", 1)

    # outputs
    for stale in ("ca_table_rows.csv", "manifest_rows.csv"):
        if os.path.exists(os.path.join(out, stale)):
            os.remove(os.path.join(out, stale))
    if os.path.isdir(os.path.join(out, "arrays")):
        shutil.rmtree(os.path.join(out, "arrays"))
    if rows:
        trows, mrows, files, external = rows
        with open(os.path.join(out, "ca_table_rows.csv"), "w", encoding="utf-8",
                  newline="") as f:
            f.write(table_csv_text(trows))
        with open(os.path.join(out, "manifest_rows.csv"), "w", encoding="utf-8",
                  newline="") as f:
            f.write(manifest_csv_text(mrows))
        os.makedirs(os.path.join(out, "arrays"))
        for name, text in files:
            write_array(os.path.join(out, "arrays", name), text)
    summary = dict(
        slug=slug, passed=all_pass, date=date, stamp=stamp,
        threads=ctx["threads"], budget_seconds=ctx["budget"],
        screen_threshold=ctx["threshold"], elapsed_seconds=round(elapsed, 2),
        problems=problems, applied=False,
        claims=[dict(line=c["line"], file=c["raw"].get("file"), t=c.get("t"),
                     v=c.get("v"), k=c.get("k"), N=c.get("N"), passed=c["passed"],
                     status=c["status"], comparison=c["comparison"],
                     previous_best=c.get("previous_best"), sha256=c.get("sha256"),
                     above_rule=list(c["above_rule"]) if c.get("above_rule") else None,
                     frame_effect=c.get("frame_effect"),
                     canonical_name=c.get("canonical_name"), reasons=c["reasons"],
                     uncovered=c["uncovered"], notes=c["notes_out"],
                     seconds={k2: round(v2, 2) for k2, v2 in c["seconds"].items()},
                     predicted_seconds=(round(c["predicted_seconds"], 2)
                                        if c.get("predicted_seconds") is not None else None))
                for c in claims])

    pending = [c["line"] for c in claims if c.get("builds_on_pending")]
    summary["builds_on_pending"] = pending
    if pending:
        report += ("\n**builds_on waits for the maintainer** (claims.csv line%s %s): it is written in words, "
                   "not as ids from `table/references.csv`. The maintainer puts the ids in claims.csv; "
                   "until then the rows are not added to the table.\n"
                   % ("" if len(pending) == 1 else "s", ", ".join(map(str, pending))))
    deferred = [c["line"] for c in claims if c.get("status") == "deferred"]
    summary["deferred"] = deferred
    if deferred:
        report += ("\n**Checked exactly after the merge** (claims.csv line%s %s): too slow to check here in the "
                   "budget per array. After the merge certificate-check.yml checks %s exactly in shards, and %s "
                   "the table only if that check passes.\n"
                   % ("" if len(deferred) == 1 else "s", ", ".join(map(str, deferred)),
                      "it" if len(deferred) == 1 else "them", "it enters" if len(deferred) == 1 else "they enter"))
    waiting = [c["line"] for c in claims if c.get("status") == "waiting"]
    summary["waiting"] = waiting
    if a.apply and rows and waiting:
        report += ("\nNot applied yet: claims.csv line%s %s wait%s for the sharded exact check of "
                   "certificate-check.yml. Nothing is added and nothing is rejected; the table workflow enters "
                   "the submission when that result is saved.\n"
                   % ("" if len(waiting) == 1 else "s", ", ".join(map(str, waiting)),
                      "s" if len(waiting) == 1 else ""))
    elif a.apply and rows and pending:
        report += "\nNot applied: builds_on is not yet ids (above). Put the ids in claims.csv on main.\n"
    elif a.apply and rows:
        trows, mrows, files, external = rows
        os.makedirs(adir, exist_ok=True)
        for name, text in files:
            dest = os.path.join(adir, name)
            if os.path.exists(dest):
                print("refusing to overwrite %s" % dest, file=sys.stderr)
                return 2
        append_text(os.path.join(a.table_dir, "ca_table.csv"),
                    table_csv_text(trows), "\r\n")
        append_text(os.path.join(a.table_dir, "MANIFEST.csv"),
                    manifest_csv_text(mrows), "\n")
        for name, text in files:
            write_array(os.path.join(adir, name), text)
        if external:
            append_external(a.table_dir, external)
        summary["applied"] = True
        report += ("\nApplied: %d rows appended to `table/ca_table.csv`, %d to "
                   "`table/MANIFEST.csv`, %d files added to `table/arrays/`, %d to `table/EXTERNAL.csv`.\n"
                   % (len(trows), len(mrows), len(files), len(external)))
    elif a.apply:
        report += "\nNot applied: the submission did not pass.\n"

    if cert_text:
        report += "\n" + cert_text
        summary["certificates_passed"] = cert_ok
    with open(os.path.join(out, "report.md"), "w", encoding="utf-8") as f:
        f.write(report)
    with open(os.path.join(out, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1)
        f.write("\n")
    print(report)
    if a.verify_only:
        kept = write_kept(a.keep_out, slug, claims) if a.keep_out else {}
        print("kept verdicts: %d of %d claims" % (len(kept), len(claims)), file=sys.stderr)
        # 5: a check of an array stopped for a reason that is not the array's (out of time, a ca_verify error):
        # the job did not finish its work, and is tried again
        return 5 if any(c.get("unkept_failure") for c in claims) else 0
    if a.apply and all_pass and cert_ok and waiting:
        return 4
    return 0 if all_pass and cert_ok and not (a.apply and pending) else 1


if __name__ == "__main__":
    sys.exit(main())
