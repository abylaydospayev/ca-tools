# How this array was built

Author: Thibaud Francony (SKEMA Business School, student)

Construction: row reduction by tabu search (Nurmela 2004 style moves). The search deletes the row
that covers the fewest 3-tuples on its own, then repairs the uncovered 3-tuples by changing the best
row each step, with a tabu tenure.

Built from: the table's `CA_2628_3_50_10.txt` (Aaron Dwyer's CA_Database, SCPHF fuse postop NCK),
through an intermediate CA(2621; 3, 50, 10) produced by the same search.

Program: public in https://github.com/thibaud360/constant-weight-codes (folder `ca/`).

Submitted by email to contact@coveringarraytools.org on 2026-12-07 and entered by the maintainer in this format.

AI tools used: yes
