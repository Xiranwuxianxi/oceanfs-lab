"""Measure the OceanSeek primitives a forkable file system would rely on."""
import json, os, statistics as st, sys, threading, time
import pymysql

HOST, PORT, PW = "127.0.0.1", 32881, os.environ["OB_PW"]
out = {}


def conn(user, pw="", db=None):
    return pymysql.connect(host=HOST, port=PORT, user=user, password=pw, database=db,
                           autocommit=True, connect_timeout=10, read_timeout=120,
                           max_allowed_packet=64 << 20)


def ms(f, *a):
    t = time.perf_counter(); r = f(*a)
    return (time.perf_counter() - t) * 1000, r


def summary(v):
    v = sorted(v)
    return dict(n=len(v), p50=round(st.median(v), 2), min=round(v[0], 2), max=round(v[-1], 2))


def step(name):
    def deco(f):
        t = time.time()
        try:
            out[name] = f()
        except Exception as e:  # one failed primitive must not hide the others
            out[name] = {"error": f"{type(e).__name__}: {e}"[:400]}
        print(f"[{time.time() - t:6.1f}s] {name}: {json.dumps(out[name])}", flush=True)
    return deco


def q(c, sql, args=None):
    with c.cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


@step("tenant")
def _():
    s = conn("root@sys", PW, "oceanbase")
    info = {"version": q(s, "select version()")[0][0]}
    info["server"] = str(q(s, "select CPU_CAPACITY, MEM_CAPACITY, MEM_ASSIGNED from GV$OB_SERVERS"))
    for mem in ("4G", "3G", "2G"):
        try:
            q(s, f"create resource unit u_{mem} max_cpu 2, memory_size '{mem}'")
            q(s, f"create resource pool p_{mem} unit='u_{mem}', unit_num=1")
            q(s, f"create tenant fs resource_pool_list=('p_{mem}') set ob_tcp_invited_nodes='%', ob_compatibility_mode='mysql'")
            info["memory"] = mem
            return info
        except pymysql.Error as e:
            info[f"fail_{mem}"] = str(e)[:200]
    raise RuntimeError(json.dumps(info))


if "error" in out["tenant"]:
    json.dump(out, open("result.json", "w"), indent=1); sys.exit(1)

for _i in range(60):
    try:
        A = conn("root@fs"); break
    except pymysql.Error:
        time.sleep(1)
q(A, "set global max_allowed_packet=67108864")
q(A, "set global ob_query_timeout=100000000")
A = conn("root@fs")
DDL = ["create table inodes(ino bigint primary key, mode int, size bigint, body varbinary(4096))",
       "create table dentries(parent bigint, name varbinary(255), ino bigint, primary key(parent,name))",
       "create table chunks(ino bigint, idx int, data longblob, primary key(ino,idx))"]
q(A, "create database src"); q(A, "use src")
for d in DDL:
    q(A, d)
q(A, "create table branch(id bigint auto_increment primary key, name varchar(200) unique, parent bigint, fork_seq bigint, head_seq bigint, last_fork_seq bigint)")
q(A, "insert into branch(name,parent,fork_seq,head_seq,last_fork_seq) values('main',0,0,1,0)")


@step("connect_ms")
def _():
    return summary([ms(lambda: conn("root@fs", db="src").close())[0] for _ in range(10)])


@step("load")
def _():
    with A.cursor() as cur:
        t, _ = ms(lambda: cur.executemany("insert into inodes values(%s,%s,%s,%s)",
                                          [(i, 33188, 2000, os.urandom(2000)) for i in range(1, 3001)]))
        cur.executemany("insert into dentries values(%s,%s,%s)", [(i // 50, b"f%d" % i, i) for i in range(1, 3001)])
    return {"3000_inline_rows_ms": round(t)}


@step("bulk_write_MiB_s")
def _():
    # Random bytes, so compression cannot flatter the result.
    blob = os.urandom(8 << 20); res = {}; ino = [10_000]
    for size_k, workers in ((256, 4), (1024, 1), (1024, 4), (1024, 8), (4096, 4), (8192, 4)):
        size = size_k << 10; total = 48 << 20; per = total // size // workers; errs = []
        cs = [conn("root@fs", db="src") for _ in range(workers)]; base = ino[0]; ino[0] += workers
        def work(w):
            try:
                for i in range(per):
                    q(cs[w], "insert into chunks values(%s,%s,_binary %s)", (base + w, i, blob[:size]))
            except Exception as e:
                errs.append(str(e)[:150])
        ts = [threading.Thread(target=work, args=(w,)) for w in range(workers)]
        t, _ = ms(lambda: ([x.start() for x in ts], [x.join() for x in ts]))
        res[f"{size_k}K_x{workers}"] = errs[0] if errs else round(per * workers * size / (1 << 20) / (t / 1000), 1)
    return res


@step("point_ms")
def _():
    r = {}
    r["select1"] = summary([ms(q, A, "select 1")[0] for _ in range(100)])
    r["pk_read"] = summary([ms(q, A, "select * from inodes where ino=%s", (i,))[0] for i in range(1, 201)])
    r["blob_1M"] = summary([ms(q, A, "select data from chunks where ino=10004 and idx=%s", (i,))[0] for i in range(20)])
    r["commit"] = summary([ms(q, A, "update branch set head_seq=head_seq+1 where id=1")[0] for _ in range(50)])
    return r


def layered(i):
    A.begin()
    q(A, "update branch set last_fork_seq=head_seq where name='main'")
    q(A, "insert into branch(name,parent,fork_seq,head_seq,last_fork_seq) select %s,id,head_seq,head_seq,0 from branch where name='main'", (f"b{i}",))
    A.commit()


@step("fork_one_row_ms")
def _():
    return summary([ms(layered, i)[0] for i in range(30)])


@step("fork_database_ms")
def _():
    stmt, ready, drop = [], [], []
    for i in range(5):
        t0 = time.perf_counter()
        q(A, f"fork database src to f{i}")
        stmt.append((time.perf_counter() - t0) * 1000)
        for _try in range(2000):
            try:
                assert q(A, f"select size from f{i}.inodes where ino=7")[0][0] == 2000; break
            except (pymysql.Error, IndexError):
                time.sleep(0.002)
        ready.append((time.perf_counter() - t0) * 1000)
        if i:
            drop.append(ms(q, A, f"drop database f{i}")[0])
    return {"statement": summary(stmt), "first_correct_read": summary(ready), "drop": summary(drop)}


@step("storage_views")
def _():
    s = conn("root@sys", PW, "oceanbase")
    return {"like_usage": [r[0] for r in q(s, "select table_name from information_schema.tables where table_schema='oceanbase' and (table_name like '%%SPACE_USAGE%%' or table_name like '%%DDL_TASK%%')")]}


json.dump(out, open("result.json", "w"), indent=1)
