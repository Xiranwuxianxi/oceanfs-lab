"""diag.py OLD NEW: two versions side by side on one machine and one OceanSeek."""
import os, random, statistics as st, subprocess, sys, tempfile, time

ms = lambda t: round((time.perf_counter() - t) * 1000, 2)

r = random.Random(1); src = tempfile.mkdtemp() + "/in"
for i in range(2000):
    d = f"{src}/p{i % 40}"; os.makedirs(d, exist_ok=True); open(f"{d}/f{i}", "wb").write(r.randbytes(16000))
who = {}
for n, b in zip(("old", "new"), sys.argv[1:]):
    e = dict(os.environ, OCEANFS_DATABASE=f"cyc{n}", OCEANFS_STATE_DIR=tempfile.mkdtemp()); w = tempfile.mkdtemp()
    def fs(*a, b=b, e=e):
        t = time.perf_counter(); x = subprocess.run([b, *a], capture_output=True, text=True, env=e); assert x.returncode == 0, x.stderr
        return ms(t)
    print(n, "import", fs("import", src, "main")); fs("mount", "main", w + "/main")
    for d, _, names in os.walk(w + "/main"):
        for x in names: open(f"{d}/{x}", "rb").read()
    who[n] = (fs, w, {k: [] for k in ("fork", "mount", "read", "usable", "unmount")})
for k in range(20):
    for n in list(who)[::1 if k % 2 else -1]:
        fs, w, res = who[n]
        a, m = fs("fork", "main", f"t{k}"), fs("mount", f"t{k}", f"{w}/t{k}")
        t = time.perf_counter(); open(f"{w}/t{k}/p7/f7", "rb").read(); r = ms(t)
        for x, v in zip(res, (a, m, r, a + m + r, fs("unmount", f"{w}/t{k}"))): res[x].append(v)
for n, (_, _, res) in who.items():
    print("CYCLE", n, {k: f"median {st.median(v):.1f} min {min(v):.1f} max {max(v):.1f}" for k, v in res.items()}, flush=True)
