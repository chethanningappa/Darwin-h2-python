"""Local accounts. Roles build on each other: viewer < investigator < expert.

viewer        totals and charts only, no claim details
investigator  also cases, questions, saved history and claim decisions
expert        also approves patterns, reads the log and adds users
"""
import hashlib, hmac, os, re, time
from .store import connect
from . import audit

ROLES = ['viewer', 'investigator', 'expert']


def allowed(role, needed):
    return role in ROLES and ROLES.index(role) >= ROLES.index(needed)


def _hash(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)


def count():
    with connect() as conn:
        return conn.execute('SELECT COUNT(*) FROM users').fetchone()[0]


def add(name, role, password, actor=None):
    """actor is the signed-in user. Only the very first account may be made without one."""
    name = name.strip().lower()
    if not re.fullmatch(r'[a-z0-9._-]{2,40}', name):
        raise ValueError('Use 2 to 40 letters, numbers, dots, dashes or underscores for the name')
    if role not in ROLES:
        raise ValueError('Unknown role')
    if len(password) < 10:
        raise ValueError('Use a password of at least 10 characters')
    salt = os.urandom(16)
    hashed = _hash(password, salt)
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        first = conn.execute('SELECT COUNT(*) FROM users').fetchone()[0] == 0
        if first and role != 'expert':
            raise ValueError('The first account must be an expert')
        if not first and not (actor and allowed(actor['role'], 'expert')):
            raise PermissionError('Only an expert can add users')
        if conn.execute('SELECT 1 FROM users WHERE name=?', [name]).fetchone():
            raise ValueError('That name is taken')
        conn.execute('INSERT INTO users (name,role,salt,password) VALUES (?,?,?,?)', [name, role, salt, hashed])
        audit.write(conn, actor['name'] if actor else name, 'system', 'add user', detail={'user': name, 'role': role})


def login(name, password):
    """Return {'name','role'} or None. Five wrong passwords lock the account for 5 minutes."""
    name = name.strip().lower()
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT role,salt,password,failed,locked_until FROM users WHERE name=?', [name]).fetchone()
        locked = bool(row) and row[4] > time.time()
        good = hmac.compare_digest(_hash(password, row[1] if row else b'0' * 16), row[2] if row else b'0' * 64) and bool(row) and not locked
        if good:
            conn.execute('UPDATE users SET failed=0,locked_until=0 WHERE name=?', [name])
        elif row and not locked:
            failed = row[3] + 1
            conn.execute('UPDATE users SET failed=?,locked_until=? WHERE name=?',
                         [0 if failed >= 5 else failed, time.time() + 300 if failed >= 5 else 0, name])
        audit.write(conn, name if row else 'unknown', 'system', 'sign in', status='done' if good else 'refused')
        return {'name': name, 'role': row[0]} if good else None
