"""sql.py tenant | freeze: prepare the test tenant, or flush its memtables."""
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
else:
    cur.execute("alter system minor freeze tenant=fs")
