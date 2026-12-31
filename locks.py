import pymysql, threading, time, sys
def con(): return pymysql.connect(host='127.0.0.1', port=int(sys.argv[1]) if len(sys.argv) > 1 else 32881, user=sys.argv[2] if len(sys.argv) > 2 else 'root@fs', autocommit=True)
a, b = con(), con(); x, y = a.cursor(), b.cursor()
x.execute("create database if not exists locks")
for c in x, y: c.execute("use locks")
x.execute("drop table if exists b")
x.execute("create table b (id bigint not null auto_increment primary key, name varbinary(255) null, parent bigint not null default 0, fork_seq bigint not null default 0, unique key b_name (name))")
def fork(name): return f"insert into b (name,parent,fork_seq) select '{name}', id, 1 from b where id=1 and name is not null for update"
for i in range(3):
    x.execute("delete from b"); x.execute("insert into b (id,name) values (1,'main')")
    # a drop in progress makes the fork wait, and then create nothing
    x.execute("begin"); x.execute("update b set name=null where id=1")
    r = []
    t = threading.Thread(target=lambda: r.append(y.execute(fork('late')))); t.start(); time.sleep(1); waited = not r
    x.execute("commit"); t.join(20)
    print('LOCKS drop first: fork waited', waited, 'rows created', r, 'OK' if waited and r == [0] else 'BAD')
    # a fork in progress makes the drop wait, after which the child is visible
    x.execute("update b set name='main' where id=1")
    y.execute("begin"); n = y.execute(fork('early'))
    r = []
    t = threading.Thread(target=lambda: r.append(x.execute("update b set name=null where id=1"))); t.start(); time.sleep(1); waited = not r
    y.execute("commit"); t.join(20)
    x.execute("select count(*) from b where parent=1"); k = x.fetchone()[0]
    print('LOCKS fork first: drop waited', waited, 'created', n, 'children', k, 'OK' if waited and k == 1 else 'BAD')
