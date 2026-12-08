# How these arrays were built

Author: Thibault Gagnaire--Peguet (InfinitySpeed), independent researcher.

Construction: project a binary covering array onto selected columns where applicable, then remove redundant rows and repair missing tuples with individual bit flips or small jointly selected sets of row deletions and bit flips. The search tracks the supports of each affected tuple. For some sets it encodes Boolean move choices and support constraints over GF(3) and checks candidate assignments using [Ziad Ramadan's UACD implementation at 070b9714](https://github.com/zizorobotics/pvsnp/tree/070b9714df4b44ade0f29bc90f80e4e588ff3e7d). Other stages use greedy redundancy removal and conventional repair. The UACD step does not certify coverage and no runtime advantage is claimed.

Built from: Willy Nilsson's [ca-tools contribution #143](https://github.com/chrispbsmolen/ca-tools/pull/143), using its cycle/complement and greedy-repair arrays. The starting files are pinned at [c6b6d61f, table/arrays](https://github.com/chrispbsmolen/ca-tools/tree/c6b6d61f6ce23b4312f6caac4ceee39bff8893bf/table/arrays): CA_906_7_23_2.txt, CA_1245_8_17_2.txt, CA_1462_8_19_2.txt, CA_2003_8_23_2.txt, CA_2558_9_17_2.txt, CA_4192_9_23_2.txt, CA_4937_10_17_2.txt and CA_6235_10_19_2.txt. Per-array provenance is in claims.csv and programs/deltas.json.

Program: run `python3 programs/rebuild.py rebuilt` from this submission directory. It fetches the pinned seed files, verifies their SHA-256, projects the stated columns (zero-based), then applies the exact multiset of row removals and insertions and sorts. It verifies the SHA-256 of every rebuilt file. To use an offline seed directory, pass it after `rebuilt`. This deterministic recipe reproduces the final witnesses without rerunning the exploratory search.

Verification: every t-column set of every witness was checked exhaustively for all 2^t patterns, independently of the search. All proposed arrays are upper bounds, not claims of optimality.

AI tools used: yes

The arrays are submitted under CC BY 4.0 with the starting constructions attributed above.
