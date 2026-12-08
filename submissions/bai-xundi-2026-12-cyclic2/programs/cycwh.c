/* cycwh.c - cycw10.c for arrays closed under complement, with half the counters.
 *
 * The array has the n cyclic shifts (n = k - F, the last F columns fixed) of m generator words and of
 * their complements, N = 2*m*n rows, binary strength t <= 10, k <= 64.  A row and its complement show
 * complementary patterns on every t-set, so the array covers pattern p on a t-set exactly when some row
 * made from a generator word itself (not its complement) shows p or its complement there.  The program
 * therefore keeps one counter per (rotation class of t-sets, pair {p, ~p}) and counts only the m*n rows of
 * the words themselves: half the counters of cycw10.c and half the work per move, for the same search.
 * cost = number of (class, pair) cells that no row shows (half the cost printed by cycw10.c when the
 * wanted weights are symmetric, wlo + whi = t).
 *
 * Patterns are read with the BMI2 instruction PEXT (one mask per class; build with -mbmi2 or -march=native).
 * Holes are kept in a list with lazy deletion (entries that are no longer holes are dropped when drawn),
 * so there is no per-cell position table.  Moves, acceptance and reloads are those of cycw10.c.
 * With -d 1 the program goes on after a success: it writes the array, takes out a word (its rows are
 * subtracted from the counters, no recount) and continues with m - 1 words, until the time is up.  The word
 * taken out is a random one (-d 1) or the one that alone covers the fewest cells (-d 2).  With -s S (seconds),
 * when m - 1 words have not been made to work within S seconds, the program goes back to the last array and
 * takes out the next word in that order instead (-d 2) or another random word (-d 1).
 * usage: cycwh t k m wlo whi seed seconds T outprefix [-i genfile] [-r reloadsec] [-f focusprob] [-x F] [-d 1|2] [-s stallsec]
 * writes <outprefix>_gen.txt (best generators so far) and, at cost 0, <outprefix>_<N>.txt (the array,
 * with -d also its words as <outprefix>_gen_<N>.txt; * the n shifts of each word, then the n shifts of each complement, as cycw10.c -c 1 writes it).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <math.h>
#include <time.h>
#include <immintrin.h>

static int t, k, m, wlo, whi, P, H;
static long nrep;
static uint64_t full, low;
static int n, F = 0;
static uint8_t (*rcol)[10];
static uint64_t *rmask;          /* the columns of each class as a bit mask: the pattern is _pext_u64(row, mask) */
static uint64_t *rot;            /* rotations of the word being changed, or of all words in recount */
static int G2;
static uint16_t *cnt;
static uint8_t want[1024], wantc[512];
static int64_t *hl; static long hlen, hcap;
static long holes;
static uint64_t *gen, *bestgen;
static uint64_t rs = 88172645463325252ULL;

static inline uint64_t xr(void) { rs ^= rs << 13; rs ^= rs >> 7; rs ^= rs << 17; return rs; }
static inline long rndl(long nn) { return (long)(((xr() >> 32) * (uint64_t)nn) >> 32); }
static inline double rndu(void) { return (xr() >> 11) * (1.0 / 9007199254740992.0); }
static double now(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return ts.tv_sec + 1e-9 * ts.tv_nsec; }
static inline uint64_t rotl(uint64_t v, int s) { if (!s) return v; uint64_t a = v & low; return (((a << s) | (a >> (n - s))) & low) | (v & ~low & full); }
static inline uint64_t word(int gg) { return gg < m ? gen[gg] : (gen[gg - m] ^ full); }
static inline int patt(uint64_t w, const uint8_t *c) { int p = 0; for (int i = 0; i < t; i++) p |= ((w >> c[i]) & 1) << i; return p; }
static inline int cp(int p) { return p ^ (-(p >> (t - 1)) & (P - 1)); }
static inline int pat(uint64_t w, long r) { return (int)_pext_u64(w, rmask[r]); }
static void push(int64_t h) {
    if (hlen == hcap) { hcap = hcap ? 2 * hcap : 1 << 16; hl = realloc(hl, hcap * sizeof *hl); if (!hl) { fprintf(stderr, "out of memory (holes)\n"); exit(3); } }
    hl[hlen++] = h;
}
static inline int ishole(int64_t h) { return cnt[h] == 0 && wantc[h % H]; }
static int cmp64(const void *a, const void *b) { int64_t x = *(const int64_t *)a, y = *(const int64_t *)b; return x < y ? -1 : x > y; }
static void compact(void) {
    long w = 0;
    for (long i = 0; i < hlen; i++) if (ishole(hl[i])) hl[w++] = hl[i];
    hlen = w;
    qsort(hl, hlen, sizeof *hl, cmp64);
    w = 0;
    for (long i = 0; i < hlen; i++) if (!w || hl[i] != hl[w - 1]) hl[w++] = hl[i];
    hlen = w;
}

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
    rmask = malloc(nrep * 8);
    for (long r = 0; r < nrep; r++) { rmask[r] = 0; for (int i = 0; i < t; i++) rmask[r] |= 1ULL << rcol[r][i]; }
    rot = malloc((size_t)m * n * 8);
    P = 1 << t; H = P / 2;
    for (int p = 0; p < P; p++) { int w = __builtin_popcount(p); want[p] = (w >= wlo && w <= whi); }
    for (int c = 0; c < H; c++) wantc[c] = want[c] || want[c ^ (P - 1)];
    cnt = calloc((size_t)nrep * H, 2);
    if (!cnt) { fprintf(stderr, "out of memory (%ld cells)\n", nrep * (long)H); exit(3); }
}

static void recount(void) {
    memset(cnt, 0, (size_t)nrep * H * 2);
    long R = (long)m * n;
    for (int g = 0; g < m; g++) for (int s = 0; s < n; s++) rot[(long)g * n + s] = rotl(gen[g], s);
    for (long r = 0; r < nrep; r++) {
        uint16_t *C = cnt + r * H;
        uint64_t M = rmask[r];
        for (long x = 0; x < R; x++) C[cp((int)_pext_u64(rot[x], M))]++;
    }
    holes = 0; hlen = 0;
    for (long i = 0; i < nrep * (long)H; i++) if (ishole(i)) { holes++; push(i); }
}

/* flip bit j of generator g (and so of its complement); returns the change of the cost */
static inline int gflip(int g, int j) {
    int d = 0;
    uint64_t v = gen[g];
    for (int s = 0; s < n; s++) rot[s] = rotl(v, s);
    for (long r = 0; r < nrep; r++) {
        const uint8_t *c = rcol[r];
        uint16_t *C = cnt + r * H;
        for (int i = 0; i < t; i++) {
            if (j < n) {
                if (c[i] >= n) continue;
                int s = c[i] - j; if (s < 0) s += n;
                int p = pat(rot[s], r), q = p ^ (1 << i), pc = cp(p), qc = cp(q);
                if (--C[pc] == 0 && wantc[pc]) { holes++; push(r * H + pc); d++; }
                if (C[qc]++ == 0 && wantc[qc]) { holes--; d--; }
            } else if (c[i] == j) {
                for (int s = 0; s < n; s++) {
                    int p = pat(rot[s], r), q = p ^ (1 << i), pc = cp(p), qc = cp(q);
                    if (--C[pc] == 0 && wantc[pc]) { holes++; push(r * H + pc); d++; }
                    if (C[qc]++ == 0 && wantc[qc]) { holes--; d--; }
                }
            }
        }
    }
    gen[g] ^= (1ULL << j);
    if (hlen > 4 * holes + 100000) compact();
    return d;
}

/* a random hole (lazy deletion of stale entries); -1 if none */
static int64_t randhole(void) {
    while (hlen > 0) {
        long i = rndl(hlen);
        int64_t h = hl[i];
        if (ishole(h)) return h;
        hl[i] = hl[--hlen];
    }
    return -1;
}

static void save_gen(const char *pre, const uint64_t *G) {
    char fn[512];
    snprintf(fn, sizeof fn, "%s_gen.txt", pre);
    FILE *f = fopen(fn, "w");
    for (int g = 0; g < m; g++) { for (int j = 0; j < k; j++) fprintf(f, "%d%s", (int)((G[g] >> j) & 1), j == k - 1 ? "\n" : " "); }
    fclose(f);
}

static void save_gen_n(const char *pre, const uint64_t *G) {
    char fn[512];
    snprintf(fn, sizeof fn, "%s_gen_%d.txt", pre, G2 * n);
    FILE *f = fopen(fn, "w");
    for (int g = 0; g < m; g++) { for (int j = 0; j < k; j++) fprintf(f, "%d%s", (int)((G[g] >> j) & 1), j == k - 1 ? "\n" : " "); }
    fclose(f);
}

/* subtract the rows of word w from the counters, then drop it (the last word takes its place) */
static void drop_word(int w) {
    for (int s = 0; s < n; s++) rot[s] = rotl(gen[w], s);
    for (long r = 0; r < nrep; r++) {
        uint16_t *C = cnt + r * H;
        uint64_t M = rmask[r];
        for (int s = 0; s < n; s++) { int pc = cp((int)_pext_u64(rot[s], M)); if (--C[pc] == 0 && wantc[pc]) { holes++; push(r * H + pc); } }
    }
    gen[w] = gen[m - 1];
    m--; G2 = 2 * m;
}

/* the word to take out: random (mode 1) or, among the words not yet tried, the one that alone covers the fewest
 * cells (mode 2); tried[] marks words of the current solution already taken out once */
static int pick_drop(int mode, const uint8_t *tried) {
    int cand = 0;
    for (int w = 0; w < m; w++) cand += !tried[w];
    if (!cand) return -1;
    if (mode == 1) { int pick = (int)rndl(cand); for (int w = 0; w < m; w++) if (!tried[w] && pick-- == 0) return w; }
    long *uniq = calloc(m, sizeof(long));
    long R = (long)m * n;
    for (int g = 0; g < m; g++) for (int s = 0; s < n; s++) rot[(long)g * n + s] = rotl(gen[g], s);
    for (long r = 0; r < nrep; r++) {
        uint16_t *C = cnt + r * H;
        uint64_t M = rmask[r];
        for (long x = 0; x < R; x++) if (C[cp((int)_pext_u64(rot[x], M))] == 1) uniq[x / n]++;
    }
    int bw = -1;
    for (int w = 0; w < m; w++) if (!tried[w] && (bw < 0 || uniq[w] < uniq[bw] || (uniq[w] == uniq[bw] && (xr() & 1)))) bw = w;
    fprintf(stderr, "drop word %d of %d: it alone covers %ld cells\n", bw, m, uniq[bw]);
    free(uniq);
    return bw;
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
    if (argc < 10) { fprintf(stderr, "usage: cycwh t k m wlo whi seed seconds T outprefix [-i genfile] [-r reloadsec] [-f focusprob] [-x F]\n"); return 2; }
    t = atoi(argv[1]); k = atoi(argv[2]); m = atoi(argv[3]); wlo = atoi(argv[4]); whi = atoi(argv[5]);
    long seed = atol(argv[6]); double secs = atof(argv[7]), T = atof(argv[8]);
    const char *pre = argv[9], *init = NULL;
    double reload = 120, pf = 0.5;
    int descend = 0; double stall = 0;
    for (int i = 10; i + 1 < argc; i += 2) {
        if (!strcmp(argv[i], "-i")) init = argv[i + 1];
        else if (!strcmp(argv[i], "-r")) reload = atof(argv[i + 1]);
        else if (!strcmp(argv[i], "-f")) pf = atof(argv[i + 1]);
        else if (!strcmp(argv[i], "-c")) { if (!atoi(argv[i + 1])) { fprintf(stderr, "cycwh is for arrays closed under complement only (-c 1)\n"); return 2; } }
        else if (!strcmp(argv[i], "-x")) F = atoi(argv[i + 1]);
        else if (!strcmp(argv[i], "-d")) descend = atoi(argv[i + 1]);
        else if (!strcmp(argv[i], "-s")) stall = atof(argv[i + 1]);
    }
    G2 = 2 * m;
    if (t < 2 || t > 10 || k < t || k > 64 || m < 1 || (long)m * k > 65000) { fprintf(stderr, "bad parameters\n"); return 2; }
    full = (k == 64) ? ~0ULL : ((1ULL << k) - 1);
    n = k - F;
    if (F < 0 || n < 2) { fprintf(stderr, "bad -x\n"); return 2; }
    low = (n == 64) ? ~0ULL : ((1ULL << n) - 1);
    rs ^= (uint64_t)seed * 0x9E3779B97F4A7C15ULL; for (int i = 0; i < 20; i++) xr();
    gen = malloc(m * 8); bestgen = malloc(m * 8);
    if (init) {
        FILE *f = fopen(init, "r");
        if (!f) { perror(init); return 2; }
        for (int g = 0; g < m; g++) { gen[g] = 0; for (int j = 0; j < k; j++) { int b; if (fscanf(f, "%d", &b) != 1) { b = (int)(xr() & 1); } gen[g] |= (uint64_t)(b & 1) << j; } }
        fclose(f);
    } else {
        double dens = ((wlo + whi) / 2.0) / t;
        for (int g = 0; g < m; g++) { gen[g] = 0; for (int j = 0; j < k; j++) if (rndu() < dens) gen[g] |= 1ULL << j; }
    }
    build();
    recount();
    long best = holes; memcpy(bestgen, gen, m * 8);
    double t0 = now(), tbest = t0, tlog = t0;
    long moves = 0;
    fprintf(stderr, "t=%d k=%d fixed=%d m=%d comp=1 N=%d weights %d..%d classes=%ld cells=%ld start cost=%ld\n", t, k, F, m, G2 * n, wlo, whi, nrep, nrep * (long)H, holes);
    int nfound = 0, msol = 0;
    uint64_t *sol = malloc(m * 8);       /* the last array found (msol words), for -s */
    uint8_t *tried = calloc(m, 1);       /* its words already taken out once */
    double tfound = t0;
  again:
    while (holes > 0) {
        int g, j;
        if (rndu() < pf) {
            int64_t h = randhole();
            if (h < 0) break;
            long r = h / H; int p = (int)(h % H);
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
        if ((moves & 63) == 0) {
            double tn = now();
            if (tn - tlog > 30) { fprintf(stderr, "[%7.1fs] cost=%ld best=%ld moves=%ld\n", tn - t0, holes, best, moves); save_gen(pre, bestgen); tlog = tn; }
            if (stall > 0 && msol && tn - tfound > stall) {
                /* back to the last array, take out another word */
                m = msol; G2 = 2 * m; memcpy(gen, sol, m * 8); recount();
                int w = pick_drop(descend, tried);
                if (w < 0) { memset(tried, 0, m); w = pick_drop(descend, tried); }
                tried[w] = 1;
                fprintf(stderr, "[%7.1fs] stalled at m=%d (best %ld): back to m=%d, taking out word %d\n", tn - t0, m - 1, best, m, w);
                drop_word(w);
                best = holes; memcpy(bestgen, gen, m * 8); tbest = tfound = now();
                continue;
            }
            if (reload > 0 && tn - tbest > reload && holes > best) { memcpy(gen, bestgen, m * 8); recount(); tbest = tn; }
            if (tn - t0 > secs) break;
        }
    }
    if (holes < best) { best = holes; memcpy(bestgen, gen, m * 8); }
    if (descend && best == 0 && m > 1 && now() - t0 < secs) {
        save_array(pre, bestgen); save_gen_n(pre, bestgen); nfound++;
        printf("FOUND N=%d t=%d k=%d weights %d..%d\n", G2 * n, t, k, wlo, whi); fflush(stdout);
        fprintf(stderr, "[%7.1fs] FOUND N=%d moves=%ld\n", now() - t0, G2 * n, moves);
        msol = m; memcpy(sol, gen, m * 8); memset(tried, 0, m);
        int w = pick_drop(descend, tried);
        tried[w] = 1;
        drop_word(w);
        best = holes; memcpy(bestgen, gen, m * 8); tbest = tfound = now();
        goto again;
    }
    save_gen(pre, bestgen);
    fprintf(stderr, "[%7.1fs] final best cost=%ld moves=%ld\n", now() - t0, best, moves);
    if (best == 0) { save_array(pre, bestgen); if (descend) save_gen_n(pre, bestgen); printf("FOUND N=%d t=%d k=%d weights %d..%d\n", G2 * n, t, k, wlo, whi); return 0; }
    printf("NOTFOUND best=%ld m=%d\n", best, m);
    return nfound ? 0 : 1;
}
