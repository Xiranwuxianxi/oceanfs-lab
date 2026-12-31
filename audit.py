import pymysql, sys
db, who = sys.argv[1], sys.argv[2]
c = pymysql.connect(host='127.0.0.1', port=32881, user='root@fs', autocommit=True); x = c.cursor()
x.execute("select count(*), min(request_time), max(request_time) from oceanbase.GV$OB_SQL_AUDIT"); print('PROBE audit rows', x.fetchone())
cols = "request_time, elapsed_time, net_wait_time, queue_time, decode_time, get_plan_time, execute_time, is_hit_plan, total_wait_time_micro, event, wait_time_micro, retry_cnt, sid, ret_code"
x.execute(f"select {cols}, query_sql from oceanbase.GV$OB_SQL_AUDIT where db_name=%s and (query_sql like 'INSERT INTO ofs_branch%%') order by request_time", (db,))
t0 = None
for r in x.fetchall():
    t0 = t0 or r[0]
    print('PROBE audit', who, f"+{(r[0] - t0) / 1e6:.2f}s elapsed {r[1] / 1000:.1f} net {r[2] / 1000:.1f} queue {r[3] / 1000:.1f} decode {r[4] / 1000:.1f} plan {r[5] / 1000:.1f} exec {r[6] / 1000:.1f} hit {r[7]} waits {(r[8] or 0) / 1000:.1f} [{r[9]} {(r[10] or 0) / 1000:.1f}] retry {r[11]} sid {r[12]} ret {r[13]}", ' '.join(r[14].split())[:110])
x.execute(f"select elapsed_time, get_plan_time, execute_time, is_hit_plan, event, wait_time_micro, query_sql from oceanbase.GV$OB_SQL_AUDIT where db_name=%s and elapsed_time>40000 and request_time > (select max(request_time)-4000000 from oceanbase.GV$OB_SQL_AUDIT where db_name=%s) order by request_time limit 15", (db, db))
for r in x.fetchall(): print('PROBE slow', who, r[:6], ' '.join(str(r[6]).split())[:80])
