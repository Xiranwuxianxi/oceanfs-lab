"""sql.py tenant | size | freeze: prepare the test tenant, or flush its memtables."""
import os, sys, time, pymysql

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
    for v in ("CDB_OB_TABLET_REPLICAS", "GV$OB_TENANT_RESOURCE_LIMIT", "CDB_OB_DATA_DISK_USAGE", "GV$OB_UNITS", "CDB_OB_TABLE_SPACE_USAGE"):
        try:
            cur.execute(f"select * from {v} limit 3"); print(v, [d[0] for d in cur.description], cur.fetchall())
        except pymysql.Error as e:
            print(v, e)
else:
    cur.execute("alter system minor freeze tenant=fs")
