"""Append-only audit log. Each entry's hash covers the one before it, so edits show up in verify().

Someone with full access to the database file could still rebuild the whole chain or cut off
the newest entries. For stronger proof, copy the latest hash somewhere else regularly.
"""
import hashlib, json, logging, os
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
import pandas as pd
from .store import ROOT, connect

FIELDS = ['at', 'run_id', 'actor', 'agent', 'action', 'claim_id', 'status', 'detail', 'previous_hash']


def logger():
    """Technical log for errors: data/logs/darwin.log, up to four files of 1 MB."""
    log = logging.getLogger('darwin')
    if not log.handlers:
        folder = Path(os.getenv('DARWIN_LOGS') or ROOT / 'data/logs')
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(folder / 'darwin.log', maxBytes=1_000_000, backupCount=3, encoding='utf-8')
        handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
        log.addHandler(handler)
        log.setLevel(logging.INFO)
    return log


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def digest(values):
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


def write(conn, actor, agent, action, status='done', claim_id='', detail=None, run_id=''):
    """Add an entry inside the caller's transaction, so an action and its log succeed or fail together."""
    if not conn.in_transaction:
        conn.execute('BEGIN IMMEDIATE')
    last = conn.execute('SELECT hash FROM audit_log ORDER BY id DESC LIMIT 1').fetchone()
    values = [now(), run_id, actor, agent, action, str(claim_id), status,
              json.dumps(detail or {}, ensure_ascii=False, default=str), last[0] if last else '']
    conn.execute(f"INSERT INTO audit_log ({','.join(FIELDS)},hash) VALUES ({','.join('?' * 10)})", values + [digest(values)])


def record(actor, agent, action, **kw):
    with connect() as conn:
        write(conn, actor, agent, action, **kw)
    logger().info('%s %s %s %s %s', actor, agent, action, kw.get('claim_id', ''), kw.get('status', 'done'))


def entries(limit=5000):
    with connect() as conn:
        rows = conn.execute(f"SELECT id,{','.join(FIELDS[:-1])} FROM audit_log ORDER BY id DESC LIMIT ?", [limit]).fetchall()
    return pd.DataFrame(rows, columns=['id'] + FIELDS[:-1])


def verify():
    """Return (ok, message) after recomputing every hash."""
    previous, count = '', 0
    with connect() as conn:
        for row in conn.execute(f"SELECT id,{','.join(FIELDS)},hash FROM audit_log ORDER BY id"):
            values = list(row[1:-1])
            if values[-1] != previous or digest(values) != row[-1]:
                return False, f'Entry {row[0]} was changed, or an entry before it is missing'
            previous, count = row[-1], count + 1
    return True, f'All {count} entries are intact'
