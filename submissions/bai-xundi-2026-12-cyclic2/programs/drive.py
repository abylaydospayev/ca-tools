"""drive.py - descending search for cyclic (optionally complement-closed) CA(N; t, k, 2) with cycw7.
usage: python3 drive.py t k m0 comp secs_per_try total_secs T [seed]
Starts at m0 words; after each success tries m-1, initialised with the found words less one.
Writes found arrays as found/CA_<N>_<t>_<k>_2.txt and logs to log_t<t>_k<k>_c<comp>.txt.
Environment: BIN (the search program, default ./cycw7), INIT (a words file for the first try, default a random start),
FIX (fixed columns, -x of cycf; default 0), MMIN (stop below this m; default 1), RELOAD (seconds without
improvement before the best state is reloaded, -r; default 60), DESCEND (1 or 2: one call of cycwh -d DESCEND for the
whole time, which goes on to m - 1 by itself after each success; for the large cases, where a restart costs
minutes), STALL (the -s value of cycwh)."""
import sys, subprocess, os, time, random, re
t, k, m, comp, per, total, T = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6]), sys.argv[7]
seed = int(sys.argv[8]) if len(sys.argv) > 8 else 1
os.makedirs('found', exist_ok=True)
FIX = int(os.environ.get('FIX', '0'))
SUF = ('' if comp else '_c0') + ('_x%d' % FIX if FIX else '')   # '' for the complement-closed arrays without fixed columns
pre = 'run_t%d_k%d_c%d%s' % (t, k, comp, '_x%d' % FIX if FIX else '')
log = open('log_t%d_k%d_c%d%s.txt' % (t, k, comp, '_x%d' % FIX if FIX else ''), 'a')
t0 = time.time(); init = os.environ.get('INIT'); best = None
MMIN = int(os.environ.get('MMIN', '1'))
DESC = int(os.environ.get('DESCEND', '0'))
while time.time() - t0 < total and m >= MMIN:
    args = [os.environ.get('BIN', './cycw7'), str(t), str(k), str(m), '0', str(t), str(seed), str(min(per, total - (time.time() - t0))), T, pre, '-c', str(comp), '-r', os.environ.get('RELOAD', '60')] + (['-x', str(FIX)] if FIX else [])
    if init: args += ['-i', init]
    if DESC:
        args[7] = str(total - (time.time() - t0))
        args += ['-d', str(DESC)] + (['-s', os.environ['STALL']] if os.environ.get('STALL') else [])
    with open(pre + '.err', 'a') as ef:          # the program's progress lines, readable while it runs
        pos = ef.tell()
        r = subprocess.run(args, stdout=subprocess.PIPE, stderr=ef, text=True)
    with open(pre + '.err') as ef:
        ef.seek(pos); r.stderr = ef.read()
    if DESC:
        for Ns in re.findall(r'FOUND N=(\d+)', r.stdout):
            N = int(Ns); mm = N // ((k - FIX) * (1 + comp))
            os.replace('%s_%d.txt' % (pre, N), 'found/CA_%d_%d_%d_2%s.txt' % (N, t, k, SUF))
            os.replace('%s_gen_%d.txt' % (pre, N), 'found/gen_%d_%d_%d_c%d%s.txt' % (N, t, k, comp, '_x%d' % FIX if FIX else ''))
            print('m=%d N=%d FOUND (descend)' % (mm, N), file=log, flush=True)
            best = N if best is None else min(best, N)
        last = [l for l in r.stderr.splitlines() if 'final' in l]
        mn = re.search(r'NOTFOUND best=(\d+) m=(\d+)', r.stdout)
        print('%s %s' % (r.stdout.strip().splitlines()[-1] if r.stdout.strip() else '', last[-1] if last else ''), file=log, flush=True)
        seed += 1
        if mn:
            m = int(mn.group(2)); init = '%s_gen.txt' % pre
        else:
            break
        continue
    N = m * (k - FIX) * (1 + comp)
    last = [l for l in r.stderr.splitlines() if 'final' in l]
    print('m=%d N=%d %s %s' % (m, N, r.stdout.strip(), last[-1] if last else ''), file=log, flush=True)
    seed += 1
    if r.returncode == 0:
        best = N
        os.replace('%s_%d.txt' % (pre, N), 'found/CA_%d_%d_%d_2%s.txt' % (N, t, k, SUF))
        os.replace('%s_gen.txt' % pre, 'found/gen_%d_%d_%d_c%d%s.txt' % (N, t, k, comp, '_x%d' % FIX if FIX else ''))
        words = [l for l in open('found/gen_%d_%d_%d_c%d%s.txt' % (N, t, k, comp, '_x%d' % FIX if FIX else '')) if l.strip()]
        random.seed(seed); words.pop(random.randrange(len(words)))
        init = '%s_init.txt' % pre
        open(init, 'w').write(''.join(words))
        m -= 1
    else:
        # keep the best state of the failed attempt as the next start
        init = '%s_gen.txt' % pre
print('DONE best', best, file=log, flush=True)
