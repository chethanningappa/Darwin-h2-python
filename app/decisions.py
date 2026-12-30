"""Decisions made by people. They are never edited: a later decision is a new entry."""
import pandas as pd
from . import audit
from .store import connect
from .users import allowed

CHOICES = ['Request documents', 'Investigate further', 'Clear: no concern', 'Confirmed genuine', 'Confirmed fraud']
FINAL = {'Confirmed genuine': 0, 'Confirmed fraud': 1}  # Only these count as proven results.
COLUMNS = ['id', 'claim_id', 'decision', 'reason', 'reviewer', 'at', 'risk_score', 'risk_level', 'route', 'signals']


def decide(claim, decision, reason, user):
    if not allowed(user['role'], 'investigator'):
        raise PermissionError('Only an investigator or expert can decide on claims')
    if decision not in CHOICES:
        raise ValueError('Choose a decision')
    if len(reason.strip()) < 10:
        raise ValueError('Give a reason of at least 10 characters')
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute(f"INSERT INTO decisions ({','.join(COLUMNS[1:])}) VALUES ({','.join('?' * 9)})",
                     [claim['claim_id'], decision, reason.strip(), user['name'], audit.now(), claim['risk_score'],
                      claim['risk_level'], claim['route'], '; '.join(claim['signals'])])
        audit.write(conn, user['name'], 'person', 'decide claim', claim_id=claim['claim_id'], detail={'decision': decision, 'reason': reason.strip()})


def latest():
    """The newest decision for each claim."""
    with connect() as conn:
        rows = conn.execute(f"SELECT {','.join(COLUMNS)} FROM decisions WHERE id IN (SELECT MAX(id) FROM decisions GROUP BY claim_id) ORDER BY id DESC").fetchall()
    return pd.DataFrame(rows, columns=COLUMNS)


def outcomes():
    d = latest()
    d = d[d.decision.isin(FINAL)]
    return dict(zip(d.claim_id, d.decision.map(FINAL)))
