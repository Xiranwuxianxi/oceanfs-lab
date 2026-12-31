"""diag.py OLD NEW: two versions side by side on one machine and one OceanSeek."""
import os, random, statistics as st, subprocess, sys, tempfile, time

ms = lambda t: round((time.perf_counter() - t) * 1000, 2)

r = random.Random(1); src = tempfile.mkdtemp() + "/in"
for i in range(2000):
    d = f"{src}/p{i % 40}"; os.makedirs(d, exist_ok=True); open(f"{d}/f{i}", "wb").write(r.randbytes(16000))
res = {"old": [], "new": []}; bins = dict(zip(res, sys.argv[1:3])); rnd = random.Random(sys.argv[3])
for k in range(15):
    for n in rnd.sample(list(bins), 2):
        e = dict(os.environ, OCEANFS_DATABASE=f"first{n}{k}", OCEANFS_STATE_DIR=tempfile.mkdtemp())
        t = time.perf_counter(); x = subprocess.run([bins[n], "import", src, "main"], capture_output=True, text=True, env=e); assert x.returncode == 0, x.stderr
        res[n].append(ms(t)); subprocess.run(["pkill", "-9", "-f", bins[n] + " serve"]); time.sleep(.5)
print("PAIRS", [(round(a), round(b)) for a, b in zip(res["old"], res["new"])], flush=True)
for n, v in res.items():
    print("CYCLE first import", n, "very first", round(v[0]), "then median", round(st.median(v[1:])), "min", round(min(v[1:])), "max", round(max(v[1:])), flush=True)
