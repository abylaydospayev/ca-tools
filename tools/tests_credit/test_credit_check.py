"""Tests of tools/credit_check.py against the real table and references.

Run: python3 tools/tests_credit/test_credit_check.py   (offline, a few seconds)

The cases are the credit questions met in review so far: pull request #31 as
first submitted (Bai XunDi's deposit given as a new method of the submitter)
and as corrected (one starting array still without its reference), Bai XunDi
citing his own deposit (correct), and a DOI of someone else's deposit.
"""
import csv
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "tools"))
import builds_on as bo      # noqa: E402
import credit_check as cc   # noqa: E402

refs = bo.load(os.path.join(REPO, "table"))
with open(os.path.join(REPO, "table", "ca_table.csv"), newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))


def flags(raw, slug="test-credit"):
    ck = cc.Checker(refs, rows, repo=REPO, slug=slug, online=False)
    ids, links, errs = bo.parse(raw["builds_on"], refs)
    assert not errs, errs
    return ck.claim_flags(raw, ids, links), ck


def kinds(fl):
    return sorted(k for k, _ in fl)


SITJAR = "T. N. Sitjar (tns-research)"
POSTOP = ("Classic post-optimisation (row deletion with local re-assignment of "
          "non-essential entries) of the table's record array CA(%s)")

# 1. #31 as first submitted: Bai XunDi's deposit given as 'new'
fl, _ = flags(dict(t="3", v="8", k="12", N="954", construction=POSTOP % "955; 3, 12, 8",
                   builds_on="postop-nck2013;new doi:10.5281/zenodo.23787055",
                   credit=SITJAR, notes="", source_detail="deposit"))
assert kinds(fl) == ["deposit-as-new", "starting-array"], fl

# 2. #31 as corrected: fine where deposit-bai2026 is listed ...
fl, _ = flags(dict(t="3", v="8", k="12", N="954", construction=POSTOP % "955; 3, 12, 8",
                   builds_on="deposit-bai2026;postop-nck2013",
                   credit=SITJAR, notes="", source_detail="deposit"))
assert fl == [], fl

# 3. ... and still flagged where it is not (CA(5522; 3, 19, 14) from Bai XunDi's CA(5568)).
# Since the corrections of 2026-11-08 (table/CREDIT_CORRECTIONS.csv, Bai XunDi on issue #47) the
# row CA(5568; 3, 19, 14) itself builds on oa-bush1952 and tabu-n2004 as well, so a construction
# from it that lists neither is also flagged as inheriting them.
fl, _ = flags(dict(t="3", v="14", k="19", N="5522", construction=POSTOP % "5568; 3, 19, 14",
                   builds_on="fuse-ckrs2010;proj-c2008;postop-nck2013",
                   credit=SITJAR, notes="", source_detail="deposit"))
assert kinds(fl) == ["inherited", "starting-array"], fl
fd = dict(fl)
assert "deposit-bai2026" in fd["starting-array"] and "Bai XunDi" in fd["starting-array"], fl
assert "oa-bush1952" in fd["inherited"] and "tabu-n2004" in fd["inherited"], fl

# 4. Bai XunDi citing his own deposit as 'new' is right: no deposit-as-new flag
fl, _ = flags(dict(t="3", v="3", k="27", N="72", construction="his own construction",
                   builds_on="new doi:10.5281/zenodo.23787055", credit="Bai XunDi",
                   notes="", source_detail="deposit"), slug="bai-xundi-2026-11-part9")
assert "deposit-as-new" not in kinds(fl), fl

# 5. a 'new' DOI that is the source of rows credited to someone else
fl, _ = flags(dict(t="2", v="2", k="3", N="4", construction="x",
                   builds_on="new doi:10.5281/zenodo.23787055", credit="Someone Else",
                   notes="", source_detail="x"))
assert kinds(fl) == ["deposit-as-new"], fl

# 6. 'new' while the text names a known method
fl, _ = flags(dict(t="2", v="2", k="3", N="4", construction="randomized post-optimization",
                   builds_on="new https://example.org/m", credit="Someone Else",
                   notes="", source_detail="x"))
assert kinds(fl) == ["new-link", "new-vs-known"], fl

# 6b. 'new' that points into another submission folder of ca-tools (more in submission_links below)
fl, _ = flags(dict(t="2", v="2", k="3", N="4", construction="x",
                   builds_on="new https://github.com/someone/ca-tools/tree/abc/submissions/other-slug/programs",
                   credit="Someone Else", notes="", source_detail="x"))
assert kinds(fl) == ["deposit-as-new"], fl


def file_named_arrays():
    """Starting arrays are read both as CA(N; t, k, v) and by file name (CA_N_t_k_v.txt). Pure text."""
    import builds_on as _bo
    assert _bo.named_arrays("from CA_175_2_3927_7.txt and CA(9; 2, 4, 3)") == [(9, 2, 4, 3), (175, 2, 3927, 7)]
    assert _bo.named_arrays("CA_12_2_11_2_ab12.txt.gz, CA_12_2_11_2.txt") == [(12, 2, 11, 2)]


def submission_links():
    """'new' links into submission folders, on a temporary repository with two folders of known credit.
    Reads no submissions/ folder of the repository."""
    import tempfile
    import builds_on as _bo
    with tempfile.TemporaryDirectory() as tmp:
        for slug, who in (("mine-earlier", "Ann Example"), ("theirs", "Bob Other")):
            os.makedirs(os.path.join(tmp, "submissions", slug))
            with open(os.path.join(tmp, "submissions", slug, "claims.csv"), "w") as f:
                f.write("t,v,k,N,file,source_detail,construction,builds_on,credit,notes\n"
                        "2,2,3,4,x.txt,x,x,x,%s,\n" % who)
        mine = "new https://github.com/x/ca-tools/tree/1/submissions/mine-earlier/programs"
        theirs = "new https://github.com/x/ca-tools/blob/1/submissions/theirs/HOW.md"
        me = "Ann Example (her arrays); the product is Colbourn and Torres-Jimenez 2013"
        _n, e, _w, _l = _bo.check(mine, "x", {}, slug="now", credit=me, root=tmp)
        assert not e, e                                   # one's own earlier submission
        _n, e, _w, _l = _bo.check(theirs, "x", {}, slug="now", credit=me, root=tmp)
        assert e and "theirs" in e[0], e                  # someone else's
        _n, e, _w, _l = _bo.check(theirs, "x", {}, slug="theirs", credit=me, root=tmp)
        assert not e, e                                   # the claim's own folder
        _n, e, _w, _l = _bo.check(mine, "x", {}, slug="now", credit="", root=tmp)
        assert e, e                                       # no credit given: not shown to be the same person
        for link, credit, want in ((mine, me, False), (theirs, me, True)):
            ck = cc.Checker(refs, rows, repo=tmp, slug="now", online=False)
            ids, links, _e = bo.parse(link, refs)
            fl = ck.claim_flags(dict(t="2", v="2", k="3", N="4", construction="x", builds_on=link,
                                     credit=credit, notes="", source_detail="x"), ids, links)
            assert ("deposit-as-new" in kinds(fl)) == want, fl


def carried_methods():
    """A starting array's own method ('new <link>' in its row) is carried as 'from <link>', through a chain of
    arrays, and a CITED row of the same size gives nothing. Own rows; reads no table."""
    R = dict(bo_id=dict(id="bo-id", reference="A. Name, Title", doi="10.1/x", keywords=None),
             other=dict(id="other", reference="B. Name, Title", doi="10.1/cited", keywords=None))
    R = {"bo-id": R["bo_id"], "other": R["other"]}

    def row(N, builds_on, tier="VERIFIED"):
        return dict(N=str(N), t="2", k="5", v="3", tier=tier, builds_on=builds_on, source_detail="", snapshot_id="")
    rows = [row(20, "bo-id;new https://ex.org/m"), row(20, "other", "CITED")]

    def chk(value, text):
        return bo.check(value, "x", R, rows=rows, text=text, me=("9", "2", "5", "3"))
    n, e, w, l = chk("bo-id", "from CA_20_2_5_3.txt")
    assert n == "bo-id;from https://ex.org/m" and not e and not l and "from https://ex.org/m" in w[0], (n, e, w, l)
    # the next array built from that one carries it on
    rows.append(row(19, n))
    n2, e, w, l = chk("other", "CA(19; 2, 5, 3)")
    assert n2 == "other;bo-id;from https://ex.org/m" and not e, (n2, e)
    # already listed, as one's own or as carried: not twice
    assert chk("bo-id;new https://ex.org/m", "CA(20; 2, 5, 3)")[0] == "bo-id;new https://ex.org/m"
    assert chk(n, "CA(20; 2, 5, 3)")[0] == n
    # the link is the DOI of a reference: its id
    rows.append(row(18, "new doi:10.1/X"))
    rows[-1]["builds_on"] = "new https://doi.org/10.1234/ab"
    R["dep"] = dict(id="dep", reference="C. Name, Data", doi="10.1234/AB", keywords=None)
    assert chk("other", "CA(18; 2, 5, 3)")[0] == "other;dep"
    # only a CITED row: its references, as before
    rows.append(row(17, "other", "CITED"))
    assert chk("bo-id", "CA(17; 2, 5, 3)")[0] == "bo-id;other"
    # the syntax
    assert bo.parse("from https://ex.org/m", R) == ([], [], [])
    assert bo.parse("from nowhere", R)[2] and bo.parse("", R)[2]


file_named_arrays()
submission_links()
carried_methods()

# 7. an author of a reference named in the text, not cited
fl, _ = flags(dict(t="2", v="2", k="3", N="4", construction="following Nayeri's idea",
                   builds_on="cphf-smc2006", credit="Someone Else", notes="", source_detail="x"))
assert kinds(fl) == ["named"], fl

# 7b. naming the builder of the starting array is credit for the array, not a method to cite,
# also when the starting array is named in source_detail (pull request #185, rows 1 and 2)
fl, _ = flags(dict(t="3", v="10", k="121", N="2658",
                   construction="joint alphabet fusion and row replacement with coverage-guided column deletion",
                   builds_on="lfsr-rms2014;postop-nck2013;fuse-ckrs2010", credit="Craig van der Galien",
                   notes="", source_detail="Christopher Smolen (Raaphorst-Moura-Stevens LFSR array). "
                                           "Root: CA_2661_3_133_11.txt."))
assert "named" not in kinds(fl), fl
fl, _ = flags(dict(t="3", v="14", k="50", N="8122",
                   construction="compatible row replacement after alphabet fusion on a projection",
                   builds_on="orthogoval-cijsss2024;postop-nck2013;fuse-ckrs2010", credit="Craig van der Galien",
                   notes="", source_detail="C. J. Colbourn, C. Ingalls, J. Jedwab, M. Saaltink, K. W. Smith & "
                                           "B. Stevens (2024); T. N. Sitjar (explicit array). "
                                           "Root: CA_8176_3_258_16.txt.gz."))
assert "named" not in kinds(fl), fl
# ... while a name with no starting array of theirs in the text is still flagged (case 7)

# 8. first-time contributor, and a known one
_, ck = flags(dict(t="2", v="2", k="3", N="4", construction="x", builds_on="cphf-smc2006",
                   credit="Someone Else", notes="", source_detail="x"))
assert [k for k, _ in ck.submission_flags(["Someone Else"])] == ["first-time"]
assert ck.submission_flags([SITJAR]) == []

# 9. author list parsing
assert cc.authors_of("P. Nayeri, C. J. Colbourn and G. Konjevod, Randomized post-optimization") \
    == ["Nayeri", "Colbourn", "Konjevod"]
assert cc.authors_of("X. Bai, Covering arrays: verified improvements") == ["Bai"]

print("all credit_check tests passed")
