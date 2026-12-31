"""sql.py tenant | size | compact: prepare the test tenant, or measure its storage."""
import os, subprocess, sys, time, pymysql

c = pymysql.connect(host="127.0.0.1", port=32881, user="root@sys", password=os.environ["OB_PW"], database="oceanbase", autocommit=True, read_timeout=300)
cur = c.cursor()
if sys.argv[1] == "tenant":
    cur.execute("create resource unit u max_cpu 2, memory_size '4G', data_disk_size '6G'")
    cur.execute("create resource pool p unit='u', unit_num=1")
    cur.execute("create tenant fs resource_pool_list=('p') set ob_tcp_invited_nodes='%', ob_compatibility_mode='mysql'")
    for _ in range(120):
        try:
            pymysql.connect(host="127.0.0.1", port=32881, user="root@fs").close(); break
        except pymysql.Error:
            time.sleep(1)
elif sys.argv[1] == "size":
    # What the database itself accounts to user tables, next to the bytes in object storage.
    cur.execute("select database_name, table_name, occupy_size, required_size from CDB_OB_TABLE_SPACE_USAGE"
                " where tenant_name='fs' and database_name not in ('oceanbase', '__recyclebin')")
    rows = cur.fetchall()
    du = subprocess.run("docker compose exec -T minio du -sb /data/oceanseek-data", shell=True, capture_output=True, text=True).stdout.split()[0]
    print(int(sum(r[3] for r in rows)))
    exact = []  # The view above misses large values at times, so also count our own rows and bytes.
    try:
        f = pymysql.connect(host="127.0.0.1", port=32881, user="root@fs", database="oceanfs", autocommit=True).cursor()
        for t, col in ("ofs_branch", "name"), ("ofs_journal", "data"), ("ofs_object", "data"):
            f.execute(f"select count(*), coalesce(sum(length({col})), 0) from {t}"); n, b = f.fetchone()
            exact.append(f"{t} {n} rows {int(b)} bytes")
    except pymysql.Error as e:
        exact.append(f"no OceanFS tables: {e.args[0]}")
    with open("space.log", "a") as f:
        print(time.strftime("%X"), "required", int(sum(r[3] for r in rows)), "occupied", int(sum(r[2] for r in rows)), "object storage", du, "tables", len(rows), *exact, file=f)
else:
    # Merge everything into its final form, so that sizes do not depend on compaction timing.
    for p in ("merger_check_interval='10s'", "ob_compaction_schedule_interval='3s'"):
        try:
            cur.execute(f"alter system set {p} tenant=fs")
        except pymysql.Error as e:
            print("not set:", p, e, flush=True)
    state = ("select frozen_scn, global_broadcast_scn, last_scn, last_finish_time, status, is_error, is_suspended from CDB_OB_MAJOR_COMPACTION"
             " where tenant_id=(select tenant_id from DBA_OB_TENANTS where tenant_name='fs')")
    cur.execute(state); before, t0, shown = cur.fetchone(), time.time(), None
    cur.execute("alter system major freeze tenant=fs")
    while time.time() - t0 < 420:
        time.sleep(1)
        cur.execute(state); now = cur.fetchone()
        if now != shown:
            print(round(time.time() - t0), "s", now, flush=True); shown = now
        if now[2] > before[2] and now[2] == now[0] and now[4] == "IDLE":
            break
    else:
        for v in ("GV$OB_COMPACTION_PROGRESS", "GV$OB_COMPACTION_DIAGNOSE_INFO"):
            cur.execute(f"select * from {v} limit 12"); print(v, [d[0] for d in cur.description], *cur.fetchall(), sep="\n")
        sys.exit("the major compaction did not finish")
