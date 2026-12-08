"""Rebuild the submission from Willy Nilsson's pinned ca-tools arrays."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import urllib.request
import sys

HERE = Path(__file__).resolve().parent
BASE = ("https://raw.githubusercontent.com/chrispbsmolen/ca-tools/"
        "c6b6d61f6ce23b4312f6caac4ceee39bff8893bf/table/arrays/")
out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("rebuilt")
out.mkdir(parents=True, exist_ok=True)
local = Path(sys.argv[2]) if len(sys.argv) > 2 else None
cache = {}
for name, spec in json.loads((HERE / "deltas.json").read_text()).items():
    seed = spec["seed"]
    if seed not in cache:
        if local is not None:
            data = (local / seed).read_bytes()
        else:
            with urllib.request.urlopen(BASE + seed, timeout=30) as response:
                data = response.read()
        cache[seed] = data
    data = cache[seed]
    assert hashlib.sha256(data).hexdigest() == spec["seed_sha256"]
    rows = Counter("".join(row[i] for i in spec["columns"])
                   for row in map(bytes.split, data.splitlines())
                   for row in [list(map(bytes.decode, row))])
    remove = Counter(spec["remove"])
    assert not (remove - rows)
    rows.subtract(remove)
    rows.update(spec["add"])
    result = "".join(" ".join(row) + "\n" for row in sorted(rows.elements())).encode()
    assert hashlib.sha256(result).hexdigest() == spec["sha256"]
    (out / name).write_bytes(result)
    print(name, spec["sha256"])
