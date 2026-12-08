/* cycw10.c - cycf.c for strength t <= 10: cyclic quilting arrays with fixed columns for binary strength t (t <= 10, k <= 64), optionally closed under
 * complement.  cycw64.c with the option -x F: the cyclic shift acts on the first n = k - F columns only, the last F
 * columns are fixed points (each word keeps its bits there in all its n shifts), N = m*n (2*m*n with -c 1).
 *
 * The array has the k cyclic shifts of each of m generator words of length k (m*k rows).  It must cover, on
 * every t-set of columns, every pattern whose weight lies in wlo..whi (a quilting array for those weights, as
 * used by Power CZ, Colbourn and Zhou 2012).  With wlo = 0 and whi = t this is a covering array.
 *
 * The array is invariant under the cyclic shift of the columns, so one t-set of every rotation class is
 * enough.  cost = number of (class, wanted pattern) pairs that no row shows.  A move flips one bit of one
 * generator; the counts are updated exactly.  Moves are either random or aimed at a hole (take a hole, look at
 * a few rows, flip one bit of the row whose pattern is closest to the missing one, as in the tabu search of
 * Nurmela 2004).  Acceptance is Metropolis at a fixed temperature; the best state is reloaded after a while
 * without improvement.  The orbit idea is that of group constructions (Meagher and Stevens 2005).
 *
 * With -c 1 every generator word also brings its complement, so the array has 2*m*k rows (the rows come in
 * complementary pairs, as in the greedy cyclic constructions with complements).
 * usage: cycw10 t k m wlo whi seed seconds T outprefix [-i genfile] [-r reloadsec] [-f focusprob] [-c 1] [-x F]
 * writes <outprefix>_gen.txt (best generators so far) and, at cost 0, <outprefix>_<N>.txt (the array).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <math.h>
#include <time.h>

static int t, k, m, wlo, whi, P;
static long nrep;
static uint64_t full, low;
static int n, F = 0;
static uint8_t (*rcol)[10];
static int comp = 0, G2;
static uint16_t *cnt;
static uint8_t want[1024];
static int *hl, *hp;
static long holes;
static uint64_t *gen, *bestgen;
static uint64_t rs = 88172645463325252ULL;

static inline uint64_t xr(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return rs; }
static inline long rndl(long n) { return (long)(((xr() >> 32) * (uint64_t)n) >> 32); }
static inline double rndu(void) { return (xr() >> 11) * (1.0 / 9007199254740992.0); }
static double now(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + 1e-9 * ts.tv_nsec; }
static inline uint64_t rotl(uint64_t v, int s) { if (!s) return v; uint64_t a = v & low; return (((a << s) | (a >> (n - s))) & low) | (v & ~low & full); }
static inline uint64_t word(int gg) { return gg < m ? gen[gg] : (gen[gg - m] ^ full); }
static inline int patt(uint64_t w, const uint8_t *c) { int p = 0; for (int i = 0; i < t; i++) p |= ((w >> c[i]) & 1) << i; return p; }
static inline void addh(long i) { hp[i] = (int)holes; hl[holes++] = (int)i; }
static inline void remh(long i) { int q = hp[i], last = hl[--holes]; hl[q] = last; hp[last] = q; hp[i] = -1; }

static void build(void) {
    int idx[10];
    long cap = 1 << 12;
    for (int i = 0; i < t; i++) idx[i] = i;
    rcol = malloc(cap * 10);
    nrep = 0;
    for (;;) {
        uint64_t M = 0;
        for (int i = 0; i < t; i++) M |= 1ULL << idx[i];
        int canon = 1;
        for (int s = 1; s < n && canon; s++) if (rotl(M, s) < M) canon = 0;
        if (canon) {
            if (nrep == cap) { cap *= 2; rcol = realloc(rcol, cap * 10); }
            for (int i = 0; i < t; i++) rcol[nrep][i] = idx[i];
            nrep++;
        }
        int i = t - 1;
        while (i >= 0 && idx[i] == k - t + i) i--;
        if (i < 0) break;
        idx[i]++;
        for (int j = i + 1; j < t; j++) idx[j] = idx[j - 1] + 1;
    }
    P = 1 << t;
    for (int p = 0; p < P; p++) { int w = __builtin_popcount(p); want[p] = (w >= wlo && w <= whi); }
    cnt = calloc((size_t)nrep * P, 2);
    hl = malloc(nrep * P * sizeof(int));
    hp = malloc(nrep * P * sizeof(int));
}

static void recount(void) {
    memset(cnt, 0, (size_t)nrep * P * 2);
    holes = 0;
    for (long r = 0; r < nrep; r++) {
        uint16_t *C = cnt + r * P;
        for (int g = 0; g < G2; g++) for (int s = 0; s < n; s++) C[patt(rotl(word(g), s), rcol[r])]++;
    }
    for (long i = 0; i < nrep * P; i++) { hp[i] = -1; if (want[i & (P - 1)] && !cnt[i]) addh(i); }
}

/* flip bit j of generator g; returns the change of the cost */
static inline int gflip(int g, int j) {
    int d = 0;
    for (int h = 0; h <= comp; h++) {
        uint64_t v = h ? (gen[g] ^ full) : gen[g];
        for (long r = 0; r < nrep; r++) {
            const uint8_t *c = rcol[r];
            uint16_t *C = cnt + r * P;
            for (int i = 0; i < t; i++) {
                if (j < n) {
                    if (c[i] >= n) continue;
                    int s = c[i] - j; if (s < 0) s += n;
                    int p = patt(rotl(v, s), c), q = p ^ (1 << i);
                    if (--C[p] == 0 && want[p]) { addh(r * P + p); d++; }
                    if (C[q]++ == 0 && want[q]) { remh(r * P + q); d--; }
                } else if (c[i] == j) {
                    for (int s = 0; s < n; s++) {
                        int p = patt(rotl(v, s), c), q = p ^ (1 << i);
                        if (--C[p] == 0 && want[p]) { addh(r * P + p); d++; }
                        if (C[q]++ == 0 && want[q]) { remh(r * P + q); d--; }
                    }
                }
            }
        }
    }
    gen[g] ^= (1ULL << j);
    return d;
}

static void save_gen(const char *pre, const uint64_t *G) {
    char fn[512];
    snprintf(fn, sizeof fn, "%s_gen.txt", pre);
    FILE *f = fopen(fn, "w");
    for (int g = 0; g < m; g++) { for (int j = 0; j < k; j++) fprintf(f, "%d%s", (int)((G[g] >> j) & 1), j == k - 1 ? "\n" : " "); }
    fclose(f);
}

static void save_array(const char *pre, const uint64_t *G) {
    char fn[512];
    snprintf(fn, sizeof fn, "%s_%d.txt", pre, G2 * n);
    FILE *f = fopen(fn, "w");
    for (int g = 0; g < G2; g++) for (int s = 0; s < n; s++) {
        uint64_t w = rotl(g < m ? G[g] : (G[g - m] ^ full), s);
        for (int j = 0; j < k; j++) fprintf(f, "%d%s", (int)((w >> j) & 1), j == k - 1 ? "\n" : " ");
    }
    fclose(f);
}

int main(int argc, char **argv) {
    if (argc < 10) { fprintf(stderr, "usage: cycw10 t k m wlo whi seed seconds T outprefix [-i genfile] [-r reloadsec] [-f focusprob] [-c 1] [-x F]\n"); return 2; }
    t = atoi(argv[1]); k = atoi(argv[2]); m = atoi(argv[3]); wlo = atoi(argv[4]); whi = atoi(argv[5]);
    long seed = atol(argv[6]); double secs = atof(argv[7]), T = atof(argv[8]);
    const char *pre = argv[9], *init = NULL;
    double reload = 120, pf = 0.5;
    for (int i = 10; i + 1 < argc; i += 2) {
        if (!strcmp(argv[i], "-i")) init = argv[i + 1];
        else if (!strcmp(argv[i], "-r")) reload = atof(argv[i + 1]);
        else if (!strcmp(argv[i], "-f")) pf = atof(argv[i + 1]);
        else if (!strcmp(argv[i], "-c")) comp = atoi(argv[i + 1]) ? 1 : 0;
        else if (!strcmp(argv[i], "-x")) F = atoi(argv[i + 1]);
    }
    G2 = m * (1 + comp);
    if (t < 2 || t > 10 || k < t || k > 64 || m < 1 || (long)G2 * k > 65000) { fprintf(stderr, "bad parameters\n"); return 2; }
    full = (k == 64) ? ~0ULL : ((1ULL << k) - 1);
    n = k - F;
    if (F < 0 || n < 2) { fprintf(stderr, "bad -x\n"); return 2; }
    low = (1ULL << n) - 1;
    rs ^= (uint64_t)seed * 0x9E3779B97F4A7C15ULL; for (int i = 0; i < 20; i++) xr();
    gen = malloc(m * 8); bestgen = malloc(m * 8);
    if (init) {
        FILE *f = fopen(init, "r");
        if (!f) { perror(init); return 2; }
        for (int g = 0; g < m; g++) { gen[g] = 0; for (int j = 0; j < k; j++) { int b; if (fscanf(f, "%d", &b) != 1) { b = (int)(xr() & 1); } gen[g] |= (uint64_t)(b & 1) << j; } }
        fclose(f);
    } else {
        /* random words of weight near the middle of the wanted weights, scaled to k */
        double dens = ((wlo + whi) / 2.0) / t;
        for (int g = 0; g < m; g++) { gen[g] = 0; for (int j = 0; j < k; j++) if (rndu() < dens) gen[g] |= 1ULL << j; }
    }
    build();
    recount();
    long best = holes; memcpy(bestgen, gen, m * 8);
    double t0 = now(), tbest = t0, tlog = t0;
    long moves = 0;
    fprintf(stderr, "t=%d k=%d fixed=%d m=%d comp=%d N=%d weights %d..%d classes=%ld start cost=%ld\n", t, k, F, m, comp, G2 * n, wlo, whi, nrep, holes);
    while (holes > 0) {
        int g, j;
        if (rndu() < pf) {
            long h = hl[rndl(holes)];
            long r = h / P; int p = (int)(h % P);
            const uint8_t *c = rcol[r];
            int bd = 99, bg = 0, bs = 0, bp = 0;
            for (int z = 0; z < 8; z++) {
                int gg = (int)rndl(G2), ss = (int)rndl(n);
                int q = patt(rotl(word(gg), ss), c);
                int d = __builtin_popcount(q ^ p);
                if (d < bd && d > 0) { bd = d; bg = gg; bs = ss; bp = q; }
            }
            if (bd == 99) continue;
            int diff = bp ^ p, cntd = __builtin_popcount(diff), pick = (int)rndl(cntd), i = 0;
            for (;; i++) if ((diff >> i) & 1) { if (pick-- == 0) break; }
            g = bg % m;
            if (c[i] >= n) j = c[i]; else { j = c[i] - bs; if (j < 0) j += n; }
        } else { g = (int)rndl(m); j = (int)rndl(k); }
        int d = gflip(g, j);
        moves++;
        if (d > 0 && rndu() >= exp(-d / T)) gflip(g, j);
        else if (holes < best) { best = holes; memcpy(bestgen, gen, m * 8); tbest = now(); }
        if ((moves & 1023) == 0) {
            double tn = now();
            if (tn - tlog > 30) { fprintf(stderr, "[%7.1fs] cost=%ld best=%ld moves=%ld\n", tn - t0, holes, best, moves); save_gen(pre, bestgen); tlog = tn; }
            if (reload > 0 && tn - tbest > reload && holes > best) { memcpy(gen, bestgen, m * 8); recount(); tbest = tn; }
            if (tn - t0 > secs) break;
        }
    }
    if (holes < best) { best = holes; memcpy(bestgen, gen, m * 8); }
    save_gen(pre, bestgen);
    fprintf(stderr, "[%7.1fs] final best cost=%ld moves=%ld\n", now() - t0, best, moves);
    if (best == 0) { save_array(pre, bestgen); printf("FOUND N=%d t=%d k=%d weights %d..%d\n", G2 * n, t, k, wlo, whi); return 0; }
    printf("NOTFOUND best=%ld\n", best);
    return 1;
}
