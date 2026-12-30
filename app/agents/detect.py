"""Agent 1: check the data, score every claim, and route it. It never clears or rejects a claim."""
import random
from datetime import datetime
import pandas as pd
from . import Result, execute
from .pattern import features, matches
from ..core import VERSION, score
from ..graph_engine import connect

MINIMUM = 20
ROUTES = {'investigate': 'Investigate first', 'review': 'Review', 'check data': 'Check data by hand',
          'random check': 'Random check', 'normal': 'Normal process'}


def _work(new, history, rules, graph):
    ids = set(new.claim_id)
    old = history[~history.claim_id.isin(ids)] if history is not None and len(history) else new.iloc[:0]
    data = pd.concat([old, new], ignore_index=True) if len(old) else new.reset_index(drop=True)
    if len(data) < MINIMUM:
        return Result('stopped', reason=f'Only {len(data)} claims to compare; at least {MINIMUM} are needed',
                      hand_to='the team lead, for manual review')
    graph.load(data)
    report = score(data, graph.shared())
    claims = [c for c in report['claims'] if c['claim_id'] in ids]
    rows = data.set_index('claim_id')
    table = features(data, report['claims']) if rules else None
    hits = {rule['name']: set(table.index[matches(table, rule['conditions'])]) for rule in rules}
    today = pd.Timestamp(datetime.now())
    for c in claims:
        problems = []
        if c['amount'] == 0:
            problems.append('Amount is zero')
        if rows.claim_date[c['claim_id']] > today:
            problems.append('Claim date is in the future')
        for name, found in hits.items():
            if c['claim_id'] in found:
                c['signals'].append(f'Approved pattern: {name}')
                c['pattern'] = True
        c['signals'] += problems
        c['route'] = ('check data' if problems else 'investigate' if c['risk_level'] == 'High'
                      else 'review' if c['risk_level'] == 'Medium' or c.get('pattern') else 'normal')
    # Send a few ordinary claims to people as well, or nobody learns what the scoring misses.
    normal = sorted(c['claim_id'] for c in claims if c['route'] == 'normal')
    sample = set(random.Random(','.join(normal)).sample(normal, min(len(normal), max(1, min(50, round(len(normal) * .05)))))) if normal else set()
    for c in claims:
        if c['claim_id'] in sample:
            c['route'] = 'random check'
    counts = {r: sum(c['route'] == r for c in claims) for r in ROUTES}
    return Result('done', {'claims': claims, 'counts': counts, 'data': data, 'compared_with_saved': len(old),
                           'summary': report['summary'], 'log': {'version': VERSION, 'graph': graph.name, 'graph_warning': graph.warning, 'claims': len(claims), 'compared_with_saved': len(old), **counts}})


def run(new, user, history=None, rules=(), run_id='', graph=None):
    graph = graph or connect()
    return execute('Detect', 'score claims', user, lambda: _work(new, history, rules, graph), run_id=run_id)
