# CA(321; 3, 277, 4)

Construction: Four-way partition of row groups by simulated annealing with graph coloring and local search to cover missing pairs.
Built from: Piyush Kumar's table/arrays/CA_304_3_276_4.txt, based on his table/arrays/CA_304_3_256_4.txt.
Program: Run the Python 3 recipe below in the repository root. The stored 76 labels and 17 repair strings reproduce the array exactly without a randomized search.
AI tools used: yes

I extended Piyush Kumar's table/arrays/CA_304_3_276_4.txt, preserving its rows and columns in order. Kumar used his CA(304; 3, 256, 4) based on Giovanni Arangio's additive-map construction. See submissions/kumar-2026-12-extensions/HOW.md for the starting construction and its discussion of earlier block-constant columns by Yang Yu and Matt Van Horn.

I partitioned the 76 consecutive four-row groups into four classes of 19 by simulated annealing. The new column is constant on each group. In every class all pairs touching the first 256 columns are covered. For pairs among the last 20 old columns I found 65, 57, 73 and 90 missing assignments in the respective classes. Two missing assignments conflict if they demand different values in a common column. I grouped compatible assignments by graph coloring and local search, requiring 4, 4, 4 and 5 additional rows respectively. Every pair of old columns now covers all 16 words within each class, proving coverage of every triple that uses the new column. The other triples are inherited.

Run this Python 3 recipe in the repository root.

```python
from pathlib import Path
old = Path("table/arrays/CA_304_3_276_4.txt")
A = [list(map(int, r.split())) for r in old.read_text().splitlines()]
labels = "3212323101122031030310132101322013230033100311211012133320320020232220031120"
fix = ['231013001230200213300', '011221011301212121000', '101311301231301200330', '202001311301311032010', '302112032111200120001', '320001000213232100111', '103232022333031310221', '300030033020023330121', '113102303123010001122', '311002222212303220002', '233000101130001022232', '320203101013303031132', '000330220132112311333', '002120300033221021233', '013001112312031213013', '011121230302130210123', '301230113322121212213']
B = [r + [int(labels[i//4])] for i,r in enumerate(A)]
B += [[0]*256 + list(map(int, r)) for r in fix]
assert len(B)==321 and all(len(r)==277 for r in B)
Path("CA_321_3_277_4.txt").write_bytes("".join(" ".join(map(str,r))+"\n" for r in B).encode())
```
