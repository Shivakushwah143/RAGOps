import sqlite3, json, time
from contextlib import contextmanager
from . import config

@contextmanager
def connect():
    db=sqlite3.connect(config.DATA/'events.db',timeout=10); db.row_factory=sqlite3.Row
    db.execute('CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, created REAL, payload TEXT, feedback TEXT)')
    try:
        with db: yield db
    finally: db.close()

def add(id_,payload):
    with connect() as db:
        db.execute('INSERT OR REPLACE INTO events VALUES (?,?,?,NULL)',(id_,time.time(),json.dumps(payload)))
        db.execute('DELETE FROM events WHERE id IN (SELECT id FROM events ORDER BY created DESC LIMIT -1 OFFSET 5000)')

def feedback(id_,label):
    with connect() as db: return db.execute('UPDATE events SET feedback=? WHERE id=?',(label,id_)).rowcount

def read(limit=100):
    with connect() as db:
        return [dict(json.loads(r['payload']),id=r['id'],created=r['created'],feedback=r['feedback']) for r in db.execute('SELECT * FROM events ORDER BY created DESC LIMIT ?',(limit,))]
