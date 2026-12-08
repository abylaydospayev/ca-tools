/* cycver.c - exact check of a binary covering array whose rows are invariant under the cyclic shift of the columns.
 * usage: cycver file t [threads]
 * 1. reads the N x k array (k <= 64), 2. checks that the multiset of rows is invariant under the shift
 * j -> j+1 mod k of the columns (for every row r, r and its shift occur equally often), 3. checks every
 * t-set of columns that is the smallest of its rotation class (every t-set is a shift of one of them, and
 * by 2. a shift preserves coverage): all 2^t patterns must occur.  Prints the number of uncovered
 * (set, pattern) pairs; exit 0 when the array is a CA(N; t, k, 2).  Patterns are read with PEXT.
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <immintrin.h>
#include <pthread.h>

static int t, k, N, nth = 1;
static uint64_t *rows, full;
static uint64_t *reps; static long nrep;
static long bad[64];

static uint64_t rot1(uint64_t v) { return ((v << 1) | (v >> (k - 1))) & full; }
static int cmpu(const void *a, const void *b) { uint64_t x = *(const uint64_t *)a, y = *(const uint64_t *)b; return x < y ? -1 : x > y; }

static void *work(void *arg) {
    long id = (long)arg, P = 1L << t, W = (P + 63) / 64;
    uint64_t *bm = malloc(W * 8);
    for (long r = id; r < nrep; r += nth) {
        memset(bm, 0, W * 8);
        uint64_t M = reps[r];
        for (int i = 0; i < N; i++) { uint64_t p = _pext_u64(rows[i], M); bm[p >> 6] |= 1ULL << (p & 63); }
        for (long w = 0; w < W; w++) {
            uint64_t want = (w == W - 1 && (P & 63)) ? ((1ULL << (P & 63)) - 1) : ~0ULL;
            bad[id] += __builtin_popcountll(want & ~bm[w]);
        }
    }
    free(bm);
    return NULL;
}

int main(int argc, char **argv) {
    if (argc < 3) { fprintf(stderr, "usage: cycver file t [threads]\n"); return 2; }
    t = atoi(argv[2]); if (argc > 3) nth = atoi(argv[3]); if (nth < 1 || nth > 64) nth = 1;
    FILE *f = fopen(argv[1], "r"); if (!f) { perror(argv[1]); return 2; }
    long cap = 1 << 16; rows = malloc(cap * 8); N = 0; k = -1;
    char line[4096];
    while (fgets(line, sizeof line, f)) {
        uint64_t r = 0; int c = 0;
        for (char *p = line; *p; p++) {
            if (*p == '0' || *p == '1') { if (c >= 64) { fprintf(stderr, "more than 64 columns\n"); return 2; } r |= (uint64_t)(*p - '0') << c; c++; }
            else if (*p != ' ' && *p != '\t' && *p != '\n' && *p != '\r') { fprintf(stderr, "bad symbol\n"); return 2; }
        }
        if (!c) continue;
        if (k < 0) k = c; else if (c != k) { fprintf(stderr, "row %d has %d columns, expected %d\n", N + 1, c, k); return 2; }
        if (N == cap) { cap *= 2; rows = realloc(rows, cap * 8); }
        rows[N++] = r;
    }
    fclose(f);
    if (k < t || t < 1 || t > 20) { fprintf(stderr, "bad t\n"); return 2; }
    full = (k == 64) ? ~0ULL : (1ULL << k) - 1;
    /* invariance: sorted rows equal sorted shifted rows */
    uint64_t *a = malloc((size_t)N * 8), *b = malloc((size_t)N * 8);
    for (int i = 0; i < N; i++) { a[i] = rows[i]; b[i] = rot1(rows[i]); }
    qsort(a, N, 8, cmpu); qsort(b, N, 8, cmpu);
    if (memcmp(a, b, (size_t)N * 8)) { printf("NOT INVARIANT under the cyclic shift of the columns\n"); return 1; }
    /* class representatives: t-sets (as masks) that are the smallest of their rotation class */
    long cap2 = 1 << 12; reps = malloc(cap2 * 8); nrep = 0;
    int idx[64]; for (int i = 0; i < t; i++) idx[i] = i;
    long total = 0;
    for (;;) {
        uint64_t M = 0; for (int i = 0; i < t; i++) M |= 1ULL << idx[i];
        total++;
        int canon = 1; uint64_t R = M;
        for (int s = 1; s < k && canon; s++) { R = rot1(R); if (R < M) canon = 0; }
        if (canon) { if (nrep == cap2) { cap2 *= 2; reps = realloc(reps, cap2 * 8); } reps[nrep++] = M; }
        int i = t - 1; while (i >= 0 && idx[i] == k - t + i) i--;
        if (i < 0) break;
        idx[i]++; for (int j = i + 1; j < t; j++) idx[j] = idx[j - 1] + 1;
    }
    pthread_t th[64];
    for (long i = 0; i < nth; i++) pthread_create(&th[i], NULL, work, (void *)i);
    long nb = 0;
    for (long i = 0; i < nth; i++) { pthread_join(th[i], NULL); nb += bad[i]; }
    printf("N=%d t=%d k=%d invariant under the cyclic shift; %ld of %ld t-sets checked (one per rotation class); uncovered pairs %ld: %s\n",
           N, t, k, nrep, total, nb, nb ? "NOT A COVERING ARRAY" : "COVERING ARRAY");
    return nb ? 1 : 0;
}
