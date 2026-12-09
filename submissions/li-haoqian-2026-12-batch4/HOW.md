# Strength-2 and Strength-3 Covering Array Improvements (Batch 4)

## Construction:
All 9 arrays were constructed using multi-start C++20 missing-tuple guided tabu search and simulated annealing post-optimization:
- **Iterative minimum-unique-loss row deletion**: removes the row causing the fewest uncovered `t`-tuples and repairs the resulting array to zero missing `t`-tuples using tabu/SA moves.
- **Column extension followed by row-deletion cascade**: extends a verified covering array by one column (`k -> k+1`) and repairs missing 2-tuples, then iteratively compresses `N` row by row.

Each submitted array is stored in canonical 0-based space-separated LF format and was verified exhaustively over all `C(k, t)` column `t`-sets.

## Built from:
- `CA_337_2_20_16.txt`: `submissions/vandergalien-tabu-reductions-2026-12/CA_341_2_20_16.txt` (Craig Vander Galien, from Oleksii Kukuiev `table/arrays/CA_357_2_20_18.txt`) -> PR #228 `CA_338_2_20_16.txt` -> `337` (supersedes PR #228 by -1 row; -5 vs table `342`, -4 vs `submissions` `341`).
- `CA_340_2_21_16.txt`: `submissions/vandergalien-tabu-reductions-2026-12/CA_343_2_21_16.txt` (Craig Vander Galien, from Christopher Smolen `table/arrays/CA_360_2_21_18.txt`) -> `340` (-4 vs table `344`, -3 vs `submissions` `343`).
- `CA_981_2_47_23.txt`: `submissions/vandergalien-tabu-reductions-2026-12/CA_1010_2_47_23.txt` (Craig Vander Galien, from Christopher Smolen `table/arrays/CA_23805_3_48_23.txt.gz`) -> `1009 -> 987 -> 986 -> 981` (-38 vs table `1019`, -29 vs `submissions` `1010`).
- `CA_989_2_48_23.txt`: column extension (`k=47 -> 48`) from intermediate `CA(987; 2, 47, 23)` -> `1009 -> 990 -> 989` (-30 vs table `1019`, -21 vs `submissions` `k=47 N=1010`); lineage starts from `CA_1010_2_47_23.txt` / `table/arrays/CA_23805_3_48_23.txt.gz`.
- `CA_996_2_49_23.txt`: column extension (`k=48 -> 49`) from `CA(989; 2, 48, 23)` -> `1008 -> 1002 -> 1000 -> 998 -> 997 -> 996` (-23 vs table `1019`); lineage starts from `CA_1010_2_47_23.txt` / `table/arrays/CA_23805_3_48_23.txt.gz`.
- `CA_1000_2_50_23.txt`: column extension (`k=49 -> 50`) from intermediate `CA(998; 2, 49, 23)` -> `1016 -> 1001 -> 1000` (-19 vs table `1019`); lineage starts from `CA_1010_2_47_23.txt` / `table/arrays/CA_23805_3_48_23.txt.gz`.
- `CA_1007_2_51_23.txt`: column extension (`k=50 -> 51`) from intermediate `CA(1001; 2, 50, 23)` -> `1016 -> 1012 -> 1010 -> 1008 -> 1007` (-12 vs table `1019`); lineage starts from `CA_1010_2_47_23.txt` / `table/arrays/CA_23805_3_48_23.txt.gz`.
- `CA_912_3_18_8.txt`: `table/arrays/CA_936_3_18_8.txt` (Scott Swingle, from Matt Van Horn `CA_959_3_18_8.txt`) -> PR #225 `CA_928_3_18_8.txt` -> `912` (supersedes PR #225 by -16 rows; -24 vs table/submissions `936`).
- `CA_319_3_33_5.txt`: `submissions/bai-xundi-2026-12-postopt/CA_320_3_33_5.txt` (Bai XunDi, from Alexander LaVerdi `table/arrays/CA_323_3_33_5.txt` and Mickael Bergeron `CA_325_3_33_5.txt`) -> `319` (-4 vs table `323`, -1 vs `submissions` `320`).

All starting arrays are from `chrispbsmolen/ca-tools` (`main` at `ea7b0e22fb7759b5b4db332caa19c1cf6cdd4f96`, CC BY 4.0).

## Program:
Custom C++20 missing-tuple guided tabu/SA post-optimization and column-extension solver, paired with an independent exact Python verifier checking all `C(k, t)` column `t`-sets and `v^t` tuples.


AI tools used: yes

(Added by the maintainer on 2026-12-08 from the text of pull request 230, which says "AI tools used: yes".)
