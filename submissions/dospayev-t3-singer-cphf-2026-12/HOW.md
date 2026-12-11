# dospayev-t3-singer-cphf-2026-12

Seven strength-3 covering arrays given by covering perfect hash families CPHF(n; k, q, 3) over GF(q),
with N = n(q^3 - 1) + 1 (Sherwood, Martirosyan and Colbourn 2006).

## Construction

Points of PG(2,q) are identified with Z_v, v = q^2 + q + 1: index e is the point spanned by w^e,
where w is a root of the primitive cubic x^3 = a2 x^2 + a1 x + a0 over GF(q) (the Singer cycle).
Coordinates of w^e are its coefficients on 1, w, w^2, scaled so that the last nonzero one is 1.
For q = 8, 9 the coefficients a0, a1, a2 and the coordinates are field-element codes in the Conway
basis used by tools/cphf/cphfcheck.c (GF(8): x^3+x+1, GF(9): x^2+2x+2).

With d | v and w_len = v/d, the k = r * w_len columns are indexed by (o, x), o < r, x < w_len, and
the entry in row i, column (o, x) is the point with index m_i * d * x + c[i][o] (mod v).
Shifting x by 1 acts in every row as a power of the Singer cycle (a collineation), so the family is
invariant under a cyclic group and only triples whose first column has x = 0 need checking; the
parameters m_i, c[i][o] were found by a best-response local search over these representatives.
This is the partly cyclic CPHF idea of Canli (2026) with Singer-cycle orbits as in
Raaphorst, Moura and Stevens (2014); the parameters below are new.

## Parameters

| q | n | k | N | d | orbits r | orbit length | (a0,a1,a2) | m | c[i][o] |
|---|---|---|---|---|---|---|---|---|---|
| 5 | 3 | 62 | 373 | 1 | 2 | 31 | (2, 0, 1) | [1, 3, 4] | [[0, 0], [0, 4], [0, 20]] |
| 7 | 3 | 95 | 1027 | 3 | 5 | 19 | (3, 0, 1) | [1, 2, 26] | [[12, 55, 2, 21, 52], [49, 39, 6, 28, 14], [56, 3, 32, 37, 9]] |
| 8 | 4 | 365 | 2045 | 1 | 5 | 73 | (2, 0, 1) | [1, 57, 72, 36] | [[0, 47, 16, 57, 6], [0, 2, 38, 25, 8], [0, 24, 2, 23, 49], [0, 72, 15, 15, 13]] |
| 9 | 4 | 455 | 2913 | 1 | 5 | 91 | (3, 0, 3) | [1, 18, 61, 9] | [[0, 7, 90, 9, 12], [0, 19, 53, 9, 15], [0, 68, 38, 29, 75], [0, 76, 40, 2, 12]] |
| 13 | 3 | 244 | 6589 | 3 | 4 | 61 | (2, 0, 1) | [1, 135, 134] | [[108, 47, 133, 73], [97, 34, 50, 47], [98, 180, 166, 58]] |
| 13 | 4 | 915 | 8785 | 1 | 5 | 183 | (2, 0, 1) | [1, 13, 1, 170] | [[0, 95, 163, 20, 16], [0, 38, 153, 18, 9], [0, 71, 165, 166, 35], [0, 69, 90, 3, 100]] |
| 19 | 3 | 508 | 20575 | 3 | 4 | 127 | (2, 0, 4) | [1, 247, 83] | [[0, 77, 87, 25], [0, 50, 56, 25], [0, 203, 7, 173]] |

## Rebuilding

Built from: nothing. Each family is built from scratch from the parameters in the table above.

Program: the recipe in the Construction section with the parameters in the table above. For each row,
take the primitive cubic (a0, a1, a2), the multipliers m and the offsets c[i][o], and put the point with
index m_i * d * x + c[i][o] (mod v) in row i, column (o, x). No search is needed to rebuild the families.

## Checks

Every family passed tools/cphf/cphfcheck.c of this repository (mode full, every set of 3 columns,
0 uncovered), and two independent checks of our own: determinants of all column triples over GF(q)
from the raw coordinates, and brute-force verification of the expanded covering arrays (for the
smaller ones) or of random column triples (for the larger ones).

AI tools used: yes
