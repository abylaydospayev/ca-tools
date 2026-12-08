"""builds_on.py - the published work a table row builds on.

Every row of table/ca_table.csv has a field builds_on: the ids of the
methods its construction uses, from table/references.csv, separated by
semicolons, and for a method of the submitter's own the word new followed
by a link to where it is described. Examples:

    cphf-smc2006;fuse-ckrs2010
    new https://arxiv.org/abs/2601.01234
    new https://github.com/someone/repo;fuse-ckrs2010

An array built from another array rests on that array's methods too. When one of them is its author's
own ('new' and a link), the later row carries it as the word from and the same link, since it is not
new there:

    tabu-n2004;from https://github.com/someone/repo

references.csv has the columns id, keywords, reference, doi. keywords is a
case-insensitive regular expression that matches the usual names of the
method, used to suggest ids from a construction text. Standard library only.
"""
import csv
import os
import re

HEADER = ["id", "keywords", "reference", "doi"]
ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LINK_RE = re.compile(r"^(https?://\S+|doi:\S+|arXiv:\S+)$")
# ids that name where an array came from rather than a method; they may be
# listed, but are never suggested or filled in automatically
SOURCE_IDS = {"web-colbourn", "web-tj"}


def load(table_dir):
    """id -> dict(id, keywords (compiled), reference, doi), in file order."""
    path = os.path.join(table_dir, "references.csv")
    refs = {}
    if not os.path.isfile(path):
        return refs
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != HEADER:
            raise SystemExit("table/references.csv header is %s, expected %s"
                             % (reader.fieldnames, HEADER))
        for r in reader:
            refs[r["id"]] = dict(id=r["id"], reference=r["reference"], doi=r["doi"],
                                 keywords=re.compile(r["keywords"], re.I) if r["keywords"] else None)
    return refs


class Unknown(str):
    """An error that only says a part is not a known id (the method in words, or an id missing from
    references.csv): the submission check makes it a note for the maintainer, not a failure."""


def parse(value, refs):
    """Split a builds_on value. Returns (ids, links, errors): ids known to
    references.csv, links given after 'new', and what is wrong."""
    ids, links, errors = [], [], []
    for part in (value or "").split(";"):
        part = part.strip()
        if not part:
            continue
        if part == "from" or part.startswith("from "):
            # a method of the starting array's author (carried() lists these)
            if not LINK_RE.match(part[4:].strip()):
                errors.append("'from' must be followed by the link of the starting array's method "
                              "(https://..., doi:... or arXiv:...), got %r" % part)
        elif part == "new" or part.startswith("new "):
            link = part[3:].strip()
            if not LINK_RE.match(link):
                errors.append("'new' must be followed by a link to where the method is "
                              "described (https://..., doi:... or arXiv:...), got %r" % part)
            else:
                links.append(link)
        elif part in refs:
            if part not in ids:
                ids.append(part)
        elif ID_RE.match(part):
            errors.append(Unknown("%r is not an id in table/references.csv; if the method is "
                                  "missing there, the maintainer adds it" % part))
        else:
            errors.append(Unknown("%r is neither an id from table/references.csv nor 'new' "
                                  "with a link" % part))
    if not ids and not links and not errors and not carried(value):
        errors.append("builds_on is empty: list the ids of the methods used, from "
                      "table/references.csv, or write 'new' and a link")
    return ids, links, errors


def carried(value):
    """The links given after 'from': methods of a starting array's author, in order, once each."""
    out = []
    for part in (value or "").split(";"):
        part = part.strip()
        if part.startswith("from ") and part[5:].strip() not in out:
            out.append(part[5:].strip())
    return out


def url(link):
    """The web address of a link given after 'new' or 'from'."""
    if link.startswith("doi:"):
        return "https://doi.org/" + link[4:]
    if link.startswith("arXiv:"):
        return "https://arxiv.org/abs/" + link[6:]
    return link


def suggest(text, refs):
    """Ids whose keywords match a construction text (sources excluded)."""
    out = []
    for rid, r in refs.items():
        if rid in SOURCE_IDS or r["keywords"] is None:
            continue
        if r["keywords"].search(text or ""):
            out.append(rid)
    return out


def citation(rid, refs):
    r = refs[rid]
    if r["doi"] and r["doi"] not in r["reference"] and not r["doi"].startswith("report:"):
        doi = r["doi"]
        return "%s, %s" % (r["reference"], doi if doi.startswith("arXiv:") else "doi:" + doi)
    return r["reference"]


CA_RE = re.compile(r"\bCA\(\s*(\d+)\s*;\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)")
# an array named by its file, CA_N_t_k_v.txt (or with a hash part, or gzipped), in the same N, t, k, v order
CA_FILE_RE = re.compile(r"\bCA_(\d+)_(\d+)_(\d+)_(\d+)(?:_[0-9a-f]+)?\.txt(?:\.gz)?\b")
# a link into a submission folder of ca-tools or of a fork of it
SUBMISSION_LINK_RE = re.compile(r"/ca-tools/(?:tree|blob)/[^/\s]+/submissions/([A-Za-z0-9._-]+)(?:/|$)")


def named_arrays(text):
    """(N, t, k, v) of every array the text names, as CA(N; t, k, v) or by its file name, in order, once each"""
    out = []
    for m in list(CA_RE.finditer(text or "")) + list(CA_FILE_RE.finditer(text or "")):
        key = tuple(int(x) for x in m.groups())
        if key not in out:
            out.append(key)
    return out
DOI_RE = re.compile(r"10\.\d{4,9}/[^\s,;()\"<>]+", re.I)


def from_start(text, refs, rows, me=None):
    """What a named starting array carries: for every CA(N; t, k, v) in text that is a row of the table
    (other than the claim itself, me = (N, t, k, v)), the ids its row builds on, the reference whose DOI
    its source names (its deposit or paper), and its author's own methods ('new <link>' or 'from <link>'
    there) as 'from <link>', or as the reference id when the link is the DOI of one. Sources (SOURCE_IDS)
    are left out. Where the table holds an array of that size, a CITED row of the same size gives nothing:
    the array on file is not assumed to be the one that reached the cited size (CONVENTIONS section 9)."""
    if not rows:
        return []
    by_doi = {}
    for rid, r in refs.items():
        if r.get("doi"):
            by_doi[r["doi"].lower().rstrip(".")] = rid
    out = []
    for key in named_arrays(text):
        if me and key == tuple(int(x) for x in me):
            continue
        N, t, k, v = key
        same = []
        for r in rows:
            try:
                if (int(r["N"]), int(r["t"]), int(r["k"]), int(r["v"])) == (N, t, k, v):
                    same.append(r)
            except (KeyError, ValueError):
                continue
        for r in [x for x in same if x.get("tier") != "CITED"] or same:
            for x in (r.get("builds_on") or "").split(";"):
                x = x.strip()
                m = re.match(r"(?:new|from) (\S+)$", x)
                if m:
                    d = DOI_RE.search(m.group(1))
                    x = (by_doi.get(d.group(0).lower().rstrip(".")) if d else None) or "from " + m.group(1)
                    if x.startswith("from ") and x not in out:
                        out.append(x)
                if x in refs and x not in SOURCE_IDS and x not in out:
                    out.append(x)
            src = (r.get("source_detail") or "") + " " + (r.get("snapshot_id") or "")
            for d in DOI_RE.findall(src):
                rid = by_doi.get(d.lower().rstrip("."))
                if rid and rid not in SOURCE_IDS and rid not in out:
                    out.append(rid)
    return out


def _names(credit):
    """The names in a credit text: split on ';' ',' ' and ', with any (...) notes removed."""
    text = re.sub(r"\([^)]*\)", " ", credit or "")
    return {n.strip().lower() for n in re.split(r"[;,]| and ", text) if len(n.strip()) > 2}


def same_people(a, b):
    """True when a name in one credit text appears in the other. Unknown credit counts as not shared."""
    la, lb = (a or "").lower(), (b or "").lower()
    return any(n in lb for n in _names(a)) or any(n in la for n in _names(b))


def submission_credit(slug, root="."):
    """The credit texts of a submission folder's claims, joined; empty when the folder is unknown."""
    import csv, os
    out = []
    for name in ("claims.csv", "external.csv"):
        p = os.path.join(root, "submissions", slug, name)
        if os.path.isfile(p):
            with open(p, newline="", encoding="utf-8-sig") as f:
                out += [r.get("credit", "") for r in csv.DictReader(f)]
    return ";".join(out)


def check(value, construction, refs, rows=None, text=None, me=None, slug=None, credit=None, root="."):
    """For a submitted claim: (normalized value, errors, warnings, new_links). The known methods the
    construction text names, and what a starting array named in the text carries (from_start, when the
    table rows are given), are added to builds_on (since 2026-11-28), each addition reported. With slug,
    the claim's own submission folder, and credit, its credit text: a 'new' link into another submission
    folder whose credit shares no name with this claim's credit is an error, since 'new' is only for the
    submitter's own method (since 2026-11-30). A link to one's own earlier submission stays allowed."""
    ids, links, errors = parse(value, refs)
    if slug:
        for link in links:
            m = SUBMISSION_LINK_RE.search(link)
            if m and m.group(1) != slug and not same_people(credit, submission_credit(m.group(1), root)):
                errors.append("'new %s' points to the submission %s, not to this one; 'new' is only for a "
                              "method of your own. Name the array you started from in the construction text "
                              "(CA(N; t, k, v)), and the check adds the methods it builds on" % (link, m.group(1)))
    warnings = []
    named = [s for s in suggest(construction, refs) if s not in ids]
    if named:
        ids += named
        warnings.append("added %s: the construction text names %s"
                        % (", ".join(named), "this method" if len(named) == 1 else "these methods"))
    own = carried(value)
    start = [s for s in from_start(text if text is not None else construction, refs, rows, me)
             if s not in ids and s[5:] not in links + own]
    if start:
        ids += [s for s in start if s in refs]
        own += [s[5:] for s in start if s not in refs]
        warnings.append("added %s: carried by the starting array the submission names (its methods and source)"
                        % ", ".join(start))
    norm = ";".join(ids + ["new " + l for l in links] + ["from " + l for l in own])
    return norm, errors, warnings, links
