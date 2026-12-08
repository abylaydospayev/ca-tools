# bai-xundi-2026-12-cyclic2: 7 binary covering arrays of strength 9 and 10 from cyclic words closed under complement

Construction: group construction of covering arrays (K. Meagher and B. Stevens, Group construction of covering
arrays, J. Combin. Des. 13 (2005) 70-77, doi:10.1002/jcd.20035) with the cyclic shift of the columns and the
complementation of the symbols: the rows are the cyclic shifts of m generator words of length k and of their
complements, N = 2 m n, where the shift acts on n = k - F columns and F columns (F = 0 or 1) are fixed points
(a fixed column keeps the bit of the word in all its shifts). Such an array is invariant under the group, so it
is a covering array of strength t as soon as one t-set of columns of every orbit shows all 2^t patterns. The words
were found by simulated annealing (M. B. Cohen, P. B. Gibbons, W. B. Mugridge and C. J. Colbourn, Constructing
test suites for interaction testing, ICSE 2003) on these orbits; the cost is the number of (orbit, pattern)
pairs that no row shows, a move flips one bit of one word, half of the moves aimed at a missing pattern as in
the tabu search of K. J. Nurmela (2004).

The arrays (table = the smallest N of table/ca_frame.csv at this k, main at 79be673) and the runs that found them:

    CA(6076; 9, 31, 2)  m = 98;  table 6519, table/derived.csv 10289;  `BIN=programs/cycw10 python3 programs/drive.py 9 31 116 1 600 2400 1.0 91` then `DESCEND=2 STALL=900 RELOAD=300 BIN=programs/cycwh python3 programs/drive.py 9 31 116 1 0 3000 0.5 503`
    CA(6272; 9, 32, 2)  m = 98;  table 6519, table/derived.csv 10289;  `BIN=programs/cycw10 python3 programs/drive.py 9 32 118 1 600 2400 1.0 91` then `DESCEND=2 STALL=900 RELOAD=300 BIN=programs/cycwh python3 programs/drive.py 9 32 118 1 0 3000 0.5 502`
    CA(6460; 9, 34, 2)  m = 95;  table 92752, table/derived.csv 14571;  `BIN=programs/cycw10 python3 programs/drive.py 9 34 128 1 600 5400 1.0 93` then `RELOAD=300 BIN=programs/cycwh python3 programs/drive.py 9 34 130 1 1200 14400 0.5 201` then `DESCEND=1 RELOAD=300 INIT=programs/starts/init_t9_k34_b.txt BIN=programs/cycwh python3 programs/drive.py 9 34 106 1 0 10800 0.5 241` then `DESCEND=2 STALL=1200 RELOAD=300 INIT=programs/starts/init_t9_k34_c.txt BIN=programs/cycwh python3 programs/drive.py 9 34 98 1 0 7200 0.5 501`
    CA(12876; 10, 29, 2)  m = 222;  table 142506, table/derived.csv 18672;  `RELOAD=600 BIN=programs/cycwh python3 programs/drive.py 10 29 330 1 1200 7200 0.5 311` then `DESCEND=1 RELOAD=600 INIT=programs/starts/init_t10_k29_b.txt BIN=programs/cycwh python3 programs/drive.py 10 29 278 1 0 5400 0.5 331` then `DESCEND=2 STALL=900 RELOAD=600 INIT=programs/starts/init_t10_k29_c.txt BIN=programs/cycwh python3 programs/drive.py 10 29 233 1 0 5400 0.5 506`
    CA(13860; 10, 30, 2)  m = 231;  table 169911, table/derived.csv 25190;  `DESCEND=1 RELOAD=600 BIN=programs/cycwh python3 programs/drive.py 10 30 340 1 0 5400 0.5 332` then `DESCEND=2 STALL=900 RELOAD=600 INIT=programs/starts/init_t10_k30_c.txt BIN=programs/cycwh python3 programs/drive.py 10 30 312 1 0 5400 0.5 507`
    CA(14260; 10, 31, 2)  m = 230;  table 201376, table/derived.csv 31708;  `DESCEND=2 STALL=1200 RELOAD=900 BIN=programs/cycwh python3 programs/drive.py 10 31 330 1 0 5400 0.5 508`
    CA(16100; 10, 35, 2)  m = 230;  table 376992, table/derived.csv 63012;  `programs/cycwh 10 35 370 0 10 1 150 0.5 p35 -r 0 && cp p35_gen.txt programs/starts/init_t10_k35.txt` then `RELOAD=1800 INIT=programs/starts/init_t10_k35.txt BIN=programs/cycwh python3 programs/drive.py 10 35 370 1 1800 28800 0.5 301` then `DESCEND=1 RELOAD=1800 INIT=programs/starts/init_t10_k35_b.txt BIN=programs/cycwh python3 programs/drive.py 10 35 362 1 0 21600 0.5 321` then `DESCEND=2 STALL=1800 RELOAD=1800 INIT=programs/starts/init_t10_k35_c.txt BIN=programs/cycwh python3 programs/drive.py 10 35 246 1 0 10800 0.5 505`

Built from: nothing; no array of the table is an ingredient or a start.

Program: programs/cycw7.c (t <= 8, k <= 32), programs/cycw64.c (the same with 64-bit words, k <= 64),
programs/cycf.c (cycw64.c with F fixed columns, option -x F), programs/cycw10.c (cycf.c for t <= 10) and
programs/cycwh.c (cycw10.c for arrays closed under complement with one counter per pair {p, complement of p}
of patterns: half the memory and work; its cost is half that of cycw10.c, so its T = 0.5 is cycw10.c's T = 1.0;
it reads patterns with the BMI2 instruction PEXT); `cc -O3 -march=native -o cycw7 cycw7.c -lm`, likewise for
the others. Arguments: t k m wlo whi seed seconds T prefix [-i words] [-r reload] [-c 1] [-x F]; wlo = 0 and
whi = t ask for a covering array, -c 1 for the complements. programs/drive.py runs them with m decreasing from
m0: `python3 programs/drive.py t k m0 comp seconds_per_try total_seconds T seed` (environment BIN = the program,
FIX = F, INIT = a start, MMIN = the smallest m to try, RELOAD = the -r value), each success restarts from its
words less one, each failure from its best state with the next seed. Every array of this folder was found by
the program named in its source_detail. The annealing depends on the seed and on timing, so the words in programs/words/ are its record:
`python3 programs/regen.py programs/words/<file> [F [comp]]` rebuilds every array file of this folder exactly
(source_detail gives the call). programs/cycver.c is a fast exact check of such an array: it checks that the
rows are invariant under the cyclic shift of the columns and then one t-set of every rotation class
(`cc -O3 -march=native -pthread -o cycver cycver.c`, `./cycver CA_N_t_k_2.txt t threads`).

Checking: tools/check_submission.py estimates the full check of these arrays by ca_verify (strength 9 and 10
on 29 to 35 columns) at 16 minutes to 12 hours each on 2 threads, beyond the 15 minutes per array of the
automatic check. The arrays are invariant under the cyclic shift of the columns, so they can be checked
exactly in seconds: programs/cycver.c (`cc -O3 -march=native -pthread -o cycver cycver.c`,
`./cycver CA_N_t_k_2.txt t threads`) checks that the multiset of rows is invariant under the shift of the
columns and then every t-set of columns that is the smallest of its rotation class (every t-set is a shift of
one of them), with all 2^t patterns required on each. Every array of this folder passed it (the output is in
programs/check_cycver.txt). The rows are rebuilt from the words by programs/regen.py as for the other arrays.

AI tools used: yes
