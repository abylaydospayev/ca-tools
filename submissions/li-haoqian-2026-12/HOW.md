# How these 13 covering arrays were built

Author: Li Haoqian
Affiliation: Independent researcher
AI tools used: yes

Construction: Multi-start C++20 missing-tuple guided tabu search and simulated annealing post-optimization. Starting from verified public arrays, the solver applies iterative minimum-unique-loss row deletion followed by full-unfreeze (all rows and columns mutable) one-cell tabu/SA repair to zero uncovered t-tuples, as well as column extension (appending a new column and repairing) followed by row-deletion cascades. Every submitted array is in canonical 0-based space-separated LF format and was verified exhaustively over all C(k, t) column t-sets using an independent exact Python verifier. Note that CA_477_5_12_3.txt is closed under the global cyclic symbol shift x -> (x + 1) mod 3 (159 full orbits of size 3, 0 constant rows).

Built from: All starting arrays are verified CC BY 4.0 arrays from ca-tools table/arrays/ (original constructors retain full credit):
- CA_469_3_9_7.txt: table/arrays/CA_470_3_9_7.txt (Oleksii Kukuiev)
- CA_555_3_11_7.txt: table/arrays/CA_477_3_10_7.txt (Oleksii Kukuiev)
- CA_803_3_11_8.txt: table/arrays/CA_812_3_11_8.txt (Bai XunDi)
- CA_928_3_18_8.txt: table/arrays/CA_936_3_18_8.txt (Scott Swingle)
- CA_115_3_12_4.txt, CA_117_3_13_4.txt, CA_119_3_14_4.txt: table/arrays/CA_110_3_11_4.txt (Oleksii Kukuiev)
- CA_79_3_30_3.txt: table/arrays/CA_77_3_29_3.txt (Anders Houlberg)
- CA_83_3_37_3.txt: table/arrays/CA_84_3_39_3.txt (Alexander LaVerdi)
- CA_1612_4_6_6.txt: table/arrays/CA_1615_4_6_6.txt (Scott Swingle)
- CA_2496_4_9_6.txt: table/arrays/CA_2518_4_9_6.txt (T. N. Sitjar)
- CA_2610_4_10_6.txt: table/arrays/CA_2616_4_10_6.txt (T. N. Sitjar)
- CA_477_5_12_3.txt: table/arrays/CA_483_5_12_3.txt (Scott Swingle)

Program: Custom C++20 multi-start missing-tuple tabu/SA post-optimizer compiled with g++ -O3 -std=c++20 -march=native and run on Debian 13 (9 vCPU, multi-seed parallel restarts per target cell, adaptive tabu tenure 7..25, reheating on plateau, minimum-unique-loss row deletion cascade). Every candidate array is checked before acceptance by an independent read-only Python verifier (verifying canonical 0..v-1 ASCII LF format and exhaustive coverage of all C(k, t) * v^t tuples).
