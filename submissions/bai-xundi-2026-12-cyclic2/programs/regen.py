"""regen.py - rebuild a binary covering array from its generator words.

usage: python3 regen.py WORDS [F [C]] > CA_N_t_k_2.txt
WORDS has m lines of k bits; F (default 0) is the number of fixed columns, n = k - F; C (default 1) is 1 when the
complements are taken too.  The rows are, for every word and then (C = 1) for the complement of every word (in the
order of the file), its n shifts: shift s puts bit (j - s) mod n of the word in column j < n, and bit j in a fixed
column j >= n.  N = 2 m n (C = 1) or m n (C = 0).
"""
import sys
W = [l.split() for l in open(sys.argv[1]) if l.strip()]
F = int(sys.argv[2]) if len(sys.argv) > 2 else 0
C = int(sys.argv[3]) if len(sys.argv) > 3 else 1
k = len(W[0])
n = k - F
assert all(len(w) == k for w in W)
words = W + ([['1' if b == '0' else '0' for b in w] for w in W] if C else [])
out = []
for w in words:
    for s in range(n):
        out.append(' '.join(w[(j - s) % n] if j < n else w[j] for j in range(k)))
sys.stdout.write('\n'.join(out) + '\n')
