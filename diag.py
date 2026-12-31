"""diag.py OLD NEW: where the time goes in import, mount and the first read, on real OceanSeek."""
import os, pymysql, random, shutil, statistics as st, subprocess, sys, tempfile, threading, time

ms = lambda t: round((time.perf_counter() - t) * 1000, 2)
def conn(db=None): return pymysql.connect(host="127.0.0.1", port=32881, user="root@fs", database=db, autocommit=True)
def fs(b, *a):
    t = time.perf_counter(); x = subprocess.run([b, *a], capture_output=True, text=True); assert x.returncode == 0, x.stderr
    return ms(t)

c = conn().cursor()
T = ["create table a(id bigint auto_increment primary key, name varbinary(255), unique key n(name))",
     "create table b(x bigint, y bigint, d longblob, primary key(x,y))", "create table c(x bigint, y bigint, d longblob, primary key(x,y))"]
for k in range(4):
    out = {}
    for mode in ("sequential", "parallel"):
        db = f"ddl_{mode}{k}"; t = time.perf_counter(); c.execute(f"create database {db}"); out["database"] = ms(t)
        cs = [conn(db).cursor() for _ in T]; t = time.perf_counter()
        if mode == "parallel":
            th = [threading.Thread(target=x.execute, args=(q,)) for x, q in zip(cs, T)]; [x.start() for x in th]; [x.join() for x in th]
        else:
            [cs[0].execute(q) for q in T]
        out[mode] = ms(t)
    t = time.perf_counter(); conn(); out["connect"] = ms(t)
    print("DDL", out, flush=True)

r = random.Random(1); src = tempfile.mkdtemp() + "/in"
for i in range(2000):
    d = f"{src}/p{i % 40}"; os.makedirs(d, exist_ok=True); open(f"{d}/f{i}", "wb").write(r.randbytes(16000))
def stop():
    for p in filter(str.isdigit, os.listdir("/proc")):
        try:
            if b"serve" in open(f"/proc/{p}/cmdline", "rb").read().split(b"\0"): os.kill(int(p), 9)
        except OSError: pass
    time.sleep(.5)
res = {}
for k in range(8):
    for n, b in list(zip(("old", "new"), sys.argv[1:]))[::1 if k % 2 else -1]:
        os.environ.update(OCEANFS_DATABASE=f"imp{n}{k}", OCEANFS_STATE_DIR=tempfile.mkdtemp())
        x = [fs(b, "import", src, "a"), fs(b, "import", src, "b")]; stop()
        c.execute(f"drop database imp{n}{k}"); res.setdefault(n, []).append(x)
for n, v in res.items():
    print("IMPORT", n, "first use", sorted(x[0] for x in v), "second", sorted(x[1] for x in v), flush=True)

b = sys.argv[2]; os.environ.update(OCEANFS_DATABASE="cyc", OCEANFS_STATE_DIR=tempfile.mkdtemp()); w = tempfile.mkdtemp()
fs(b, "import", src, "main"); fs(b, "mount", "main", w + "/main")
def steps(p):
    out = []
    for f in (lambda: os.stat(os.path.dirname(p)), lambda: os.stat(p), lambda: open(p, "rb").read()):
        t = time.perf_counter(); f(); out.append(ms(t))
    return out
for k in range(12):
    walk = k % 4 != 3
    a, m = [fs(b, "fork", "main", f"t{k}"), fs(b, "mount", f"t{k}", f"{w}/t{k}")]
    if k % 4 == 2: time.sleep(.2)
    s = steps(f"{w}/t{k}/p7/f7"); t = time.perf_counter()
    if walk:
        for d, _, names in os.walk(f"{w}/t{k}"):
            for n in names: open(f"{d}/{n}", "rb").read()
    print("CYCLE", dict(fork=a, mount=m, dir_file_read=s, walk=ms(t), unmount=fs(b, "unmount", f"{w}/t{k}")), "slept" if k % 4 == 2 else "", flush=True)

pid = next(p for p in filter(str.isdigit, os.listdir("/proc")) if b"serve" in open(f"/proc/{p}/cmdline", "rb").read().split(b"\0"))
tr = subprocess.Popen(["sudo", "strace", "-f", "-s", "60", "-r", "-o", "/tmp/tr", "-p", pid], stderr=subprocess.DEVNULL); time.sleep(1.5)
fs(b, "fork", "main", "traced"); print("TRACED mount", fs(b, "mount", "traced", w + "/traced"), "read", steps(w + "/traced/p7/f7"))
subprocess.run(["sudo", "pkill", "strace"]); time.sleep(.5)
subprocess.run("sudo cat /tmp/tr | grep -vE 'mprotect|madvise|rt_sig|munmap|brk' | cut -c1-170 | tail -330", shell=True)
