"""Many interleaved fork + mount + first read cycles of several binaries on one server."""
import glob, hashlib, os, random, statistics as S, subprocess, sys, tempfile, time
bins, N = sys.argv[2:], int(sys.argv[1])
work = tempfile.mkdtemp(prefix='cyc-'); r = random.Random(5); src = f'{work}/src'; want = {}
for i in range(2000):
    d = f'{src}/p{i % 40}/m{i % 7}'; os.makedirs(d, exist_ok=True)
    b = r.randbytes(min(int(r.lognormvariate(8.5, 1.6)), 4 << 20)); open(f'{d}/f{i}', 'wb').write(b); want[f'p{i % 40}/m{i % 7}/f{i}'] = b
names = sorted(want)
def env(b):
    k = os.path.basename(b)
    return dict(os.environ, OCEANFS_DATABASE=f'c_{k}', OCEANFS_DB=f'c_{k}', OCEANFS_RUNTIME_DIR=f'{work}/rt-{k}', OCEANFS_STATE_DIR=f'{work}/st-{k}', OFS_REAL=os.path.abspath('bin/new'))
E = {b: env(b) for b in bins}
def fs(b, *a):
    t = time.perf_counter(); p = subprocess.run([b, *a], capture_output=True, text=True, env=E[b], timeout=120); t = (time.perf_counter() - t) * 1000
    assert p.returncode == 0, (b, a, p.stdout, p.stderr)
    return t
def check(root):
    for n in names: assert open(f'{root}/{n}', 'rb').read() == want[n], n
for b in bins:
    k = os.path.basename(b); fs(b, 'import', src, 'main'); fs(b, 'mount', 'main', f'{work}/{k}-main'); check(f'{work}/{k}-main')
    if k == 'tiny': E[b]['OFS_SOCK'] = glob.glob(f'{work}/st-{k}/*.sock')[0]
T = {b: [] for b in bins}
for i in range(N):
    o = bins[i % len(bins):] + bins[:i % len(bins)]
    if i % 2: o.reverse()
    for b in o:
        k = os.path.basename(b); m = f'{work}/{k}-t{i}'; n = names[r.randrange(len(names))]; time.sleep(0.12)
        f = fs(b, 'fork', 'main', f't{i}'); g = fs(b, 'mount', f't{i}', m)
        t = time.perf_counter(); d = open(f'{m}/{n}', 'rb').read(); t = (time.perf_counter() - t) * 1000; assert d == want[n]
        T[b].append((f, g, t, f + g + t))
        if i % 20 == 0: check(m)
        fs(b, 'unmount', m)
q = lambda v, p: sorted(v)[int(len(v) * p)]
for b in bins:
    c = list(zip(*T[b])); print('PROBE cycle', 'root' if os.geteuid() == 0 else 'user', os.path.basename(b), 'fork %.2f mount %.2f read %.2f' % tuple(S.median(x) for x in c[:3]), 'total p25 %.2f median %.2f p75 %.2f' % (q(c[3], .25), S.median(c[3]), q(c[3], .75)), flush=True)
a = bins[0]
for b in bins[1:]: print('PROBE pairs', os.path.basename(a), 'faster than', os.path.basename(b), sum(x[3] < y[3] for x, y in zip(T[a], T[b])), 'of', N)
for b in bins:
    k = os.path.basename(b); fs(b, 'unmount', f'{work}/{k}-main')
