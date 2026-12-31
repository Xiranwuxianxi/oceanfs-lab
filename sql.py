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
    with open("space.log", "a") as f:
        print(time.strftime("%X"), "required", int(sum(r[3] for r in rows)), "occupied", int(sum(r[2] for r in rows)), "object storage", du, "tables", len(rows), file=f)
else:
    # Merge everything into its final form, so that sizes do not depend on compaction timing.
    cur.execute("select last_scn from CDB_OB_MAJOR_COMPACTION where tenant_id=(select tenant_id from DBA_OB_TENANTS where tenant_name='fs')")
    before, t0 = cur.fetchone()[0], time.time()
    cur.execute("alter system major freeze tenant=fs")
    while time.time() - t0 < 280:
        time.sleep(1)
        cur.execute("select last_scn, status from CDB_OB_MAJOR_COMPACTION where tenant_id=(select tenant_id from DBA_OB_TENANTS where tenant_name='fs')")
        last, status = cur.fetchone()
        if last > before and status == "IDLE":
            break
    else:
        sys.exit("the major compaction did not finish")
    print("compacted in", round(time.time() - t0), "s", file=open("space.log", "a"))
