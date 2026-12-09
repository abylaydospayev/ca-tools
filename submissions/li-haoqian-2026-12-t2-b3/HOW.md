# Strength-2 Covering Array Improvements (Batch 3)

## Construction:
All 6 arrays were constructed using multi-start C++20 missing-tuple guided tabu search and simulated annealing post-optimization:
- **Iterative minimum-unique-loss row deletion**: removes the row causing the fewest uncovered 2-tuples and repairs the resulting array to zero missing 2-tuples using tabu/SA moves.
- **Column extension followed by row-deletion cascade**: extends a verified covering array by one column (`k -> k+1`) and repairs missing 2-tuples, then iteratively compresses `N` row by row.

Each submitted array is stored in canonical 0-based space-separated LF format and was verified exhaustively over all `C(k, 2)` column pairs.

## Built from:
- `CA_965_2_43_23.txt`: `table/arrays/CA_1004_2_43_23.txt` (Christopher Smolen) -> PR #226 `CA_966_2_43_23.txt` -> `965` (-1 vs PR #226, -39 vs table 1004).
- `CA_973_2_44_23.txt`: `table/arrays/CA_1004_2_43_23.txt` (Christopher Smolen) -> PR #226 `CA_1003_2_44_23.txt` -> `974` -> `973` (-30 vs PR #226, -46 vs table 1019, -32 vs `submissions` k=46 N=1005).
- `CA_987_2_45_23.txt`: column extension from intermediate `CA(974; 2, 44, 23)` -> `1002` -> `987` (-32 vs table 1019, -18 vs `submissions` k=46 N=1005); lineage starts from `table/arrays/CA_1004_2_43_23.txt` (Christopher Smolen).
- `CA_1001_2_46_23.txt`: column extension from intermediate `CA(1001; 2, 45, 23)` (-18 vs table 1019, -4 vs `submissions/vandergalien-tabu-reductions-2026-12/CA_1005_2_46_23.txt` by Craig Vander Galien); lineage starts from `table/arrays/CA_1004_2_43_23.txt` (Christopher Smolen).
- `CA_338_2_20_16.txt`: `submissions/vandergalien-tabu-reductions-2026-12/CA_341_2_20_16.txt` (Craig Vander Galien, from Oleksii Kukuiev `table/arrays/CA_357_2_20_18.txt`) -> `340` -> `338` (-4 vs table 342, -3 vs `submissions` 341).
- `CA_509_2_32_17.txt`: `submissions/smolen-2026-11-cae-run-3/CA_513_2_32_17.txt` (Christopher Smolen) -> `512` -> `510` -> `509` (-4 vs table/submissions 513).

All starting arrays are from `chrispbsmolen/ca-tools` (`main` at `ea7b0e22fb7759b5b4db332caa19c1cf6cdd4f96`, CC BY 4.0).

## Program:
Custom C++20 missing-tuple guided tabu/SA post-optimization and column-extension solver, paired with an independent exact Python verifier checking all `C(k, t)` column t-sets and `v^t` tuples.


AI tools used: yes

(Added by the maintainer on 2026-12-08 from the text of pull request 228, which says "AI tools used: yes".)
