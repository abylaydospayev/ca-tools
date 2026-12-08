# How these 4 strength-2 covering arrays were built

Author: Li Haoqian
Affiliation: Independent researcher
AI tools used: yes

Construction: Multi-start C++20 missing-tuple guided tabu search and simulated annealing post-optimization. Starting from verified CC BY 4.0 public arrays in ca-tools, the solver applies iterative minimum-unique-loss row deletion followed by full-unfreeze (all rows and columns mutable) one-cell tabu/SA repair to zero uncovered 2-tuples, as well as column extension (appending a new column and repairing). Every submitted array is in canonical 0-based space-separated LF format and was verified exhaustively over all C(k, 2) column pairs using an independent exact Python verifier.

Built from: All starting arrays are verified CC BY 4.0 arrays from ca-tools table/arrays/ (original constructors retain full credit):
- CA_966_2_43_23.txt: table/arrays/CA_1004_2_43_23.txt (Christopher Smolen), reduced iteratively 1004 -> 1003 -> 995 -> 987 -> 979 -> 971 -> 969 -> 967 -> 966 (-38 rows).
- CA_1003_2_44_23.txt: table/arrays/CA_1004_2_43_23.txt (Christopher Smolen), reduced 1004 -> 1003 at k=43 and extended k=43 -> 44 at N=1003.
- CA_211_2_15_13.txt: table/arrays/CA_212_2_15_13.txt, reduced 212 -> 211 (-1 row).
- CA_185_2_16_12.txt: table/arrays/CA_186_2_16_12.txt, reduced 186 -> 185 (-1 row).

Program: Custom C++20 multi-start missing-tuple tabu/SA post-optimizer compiled with g++ -O3 -std=c++20 -march=native and run on Debian 13 (9 vCPU, multi-seed parallel restarts per target cell, adaptive tabu tenure 7..25, reheating on plateau, minimum-unique-loss row deletion cascade). Every candidate array is checked before acceptance by an independent read-only Python verifier (verifying canonical 0..v-1 ASCII LF format and exhaustive coverage of all C(k, 2) * v^2 pairs).
