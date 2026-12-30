"""Agent 4: learn simple rules from confirmed results, test them on newer claims, and propose them to an expert.

It chooses candidates on the older 70% of results only. The newest 30% is used once, as the test.
Only the measures in LABELS can be used; personal traits are not available to it.
"""
import json
from itertools import combinations
import numpy as np
import pandas as pd
from . import Result, execute
from .. import audit
from ..core import score
from ..evidence import KINDS
from ..store import connect
from ..users import allowed

LABELS = {'links': 'link points', 'agent': 'agent points', 'records': 'record points', 'time': 'time points', 'money': 'money points', 'policy': 'policy points',
          'amount_ratio': 'times the typical amount', 'witness_providers': 'providers using this witness',
          'doctor_providers': 'providers using this doctor', 'claimant_claims': 'claims by this claimant',
          'same_day': 'claims at the provider that day', 'bank_people': 'people using the bank account', 'phone_people': 'people using the phone number'}


def features(d, claims):
    points = pd.DataFrame(claims).set_index('claim_id')
    out = pd.DataFrame(index=pd.Index(d.claim_id.astype(str)))
    for kind in KINDS:
        out[kind] = points[kind + '_points'].reindex(out.index)
    out['amount_ratio'] = (d.amount / max(d.amount.median(), 1)).round(1).to_numpy()
    out['witness_providers'] = d.groupby('witness_id').provider_id.transform('nunique').fillna(0).to_numpy()
    out['doctor_providers'] = d.groupby('doctor_id').provider_id.transform('nunique').to_numpy()
    out['claimant_claims'] = d.groupby('claimant_id').claim_id.transform('size').to_numpy()
    out['same_day'] = d.groupby(['provider_id', 'claim_date']).claim_id.transform('size').to_numpy()
    for name, field in (('bank_people', 'bank_account'), ('phone_people', 'phone')):
        out[name] = d.groupby(field).claimant_id.transform('nunique').fillna(1).to_numpy() if field in d else 1
    return out


def matches(table, conditions):
    keep = pd.Series(True, index=table.index)
    for column, minimum in conditions:
        if column not in LABELS:
            raise ValueError('Unknown measure in rule')
        keep &= table[column] >= minimum
    return keep


def describe(conditions):
    return ' and '.join(f'{LABELS[c]} at least {m:g}' for c, m in conditions)


def _measure(hit, fraud, caught):
    new = hit & ~caught
    return {'new_flags': int(new.sum()), 'new_fraud': int((new & fraud).sum()),
            'precision': round(float(fraud[new].mean()), 3) if new.any() else 0.0}


def _work(d, outcomes):
    d = d.assign(claim_id=d.claim_id.astype(str)).sort_values(['claim_date', 'claim_id']).reset_index(drop=True)
    outcomes = {str(k): bool(v) for k, v in outcomes.items()}
    known = d[d.claim_id.isin(outcomes)]
    fraud_total = sum(outcomes[c] for c in known.claim_id)
    if len(known) < 60 or fraud_total < 15 or len(known) - fraud_total < 15:
        return Result('stopped', reason=f'Needs at least 60 confirmed results with 15 of each kind; has {len(known)}, {fraud_total} confirmed as fraud',
                      hand_to='investigators, to confirm more results')
    cut = known.claim_date.iloc[int(len(known) * .7)]

    def part(rows, use):
        claims = score(rows)['claims']
        table = features(rows, claims).loc[use]
        level = {c['claim_id']: c['risk_level'] for c in claims}
        return table, pd.Series([outcomes[c] for c in use], index=use), pd.Series([level[c] != 'Low' for c in use], index=use)
    # Older claims are measured without seeing newer ones.
    table, fraud, caught = part(d[d.claim_date < cut].reset_index(drop=True), list(known.claim_id[known.claim_date < cut]))
    test_table, test_fraud, test_caught = part(d, list(known.claim_id[known.claim_date >= cut]))
    if fraud.sum() < 5 or test_fraud.sum() < 3:
        return Result('stopped', reason='Too few confirmed frauds in the older or newer claims to test a rule', hand_to='investigators, to confirm more results')

    singles = [(c, float(m)) for c in LABELS for m in sorted(set(np.quantile(table[c], [.75, .9, .95]))) if m > table[c].min()]
    candidates = [[s] for s in singles] + [list(p) for p in combinations(singles, 2) if p[0][0] != p[1][0]]
    learned = []
    for conditions in candidates:
        m = _measure(matches(table, conditions), fraud, caught)
        if m['new_fraud'] >= 3 and m['precision'] >= max(.5, 2 * fraud.mean()):
            learned.append((m['new_fraud'] * m['precision'], -len(conditions), conditions, m))
    learned.sort(key=lambda x: (-x[0], -x[1], str(x[2])))
    if not learned:
        return Result('stopped', reason='No rule found fraud that the current scoring misses', hand_to='the fraud expert')
    best = learned[0]
    test = _measure(matches(test_table, best[2]), test_fraud, test_caught)
    now = round(float(test_fraud[test_caught].mean()), 3) if test_caught.any() else 0.0
    if test['new_fraud'] < 2 or test['precision'] < max(.5, now):
        return Result('stopped', reason=f"The best rule failed on newer claims ({test['new_fraud']} of {test['new_flags']} new flags were fraud)", hand_to='the fraud expert')
    metrics = {'learning': best[3], 'test': test, 'current_precision': now, 'rules_tried': len(candidates)}
    return Result('done', {'name': describe(best[2]), 'conditions': best[2], 'metrics': metrics, 'log': {'rule': describe(best[2]), **metrics}},
                  hand_to='the fraud expert')


def propose(d, outcomes, user, run_id=''):
    def work():
        if not allowed(user['role'], 'expert'):
            return Result('refused', reason='Only an expert can look for new patterns', hand_to='the fraud expert')
        result = _work(d, outcomes)
        if result.status == 'done':
            o = result.output
            with connect() as conn:
                if conn.execute("SELECT 1 FROM pattern_rules WHERE name=? AND status IN ('proposed','approved')", [o['name']]).fetchone():
                    return Result('stopped', reason='That rule is already proposed or approved', hand_to='the fraud expert')
                conn.execute("INSERT INTO pattern_rules (name,conditions,metrics,status,proposed_at) VALUES (?,?,?,'proposed',?)",
                             [o['name'], json.dumps(o['conditions']), json.dumps(o['metrics']), audit.now()])
        return result
    return execute('Pattern', 'propose rule', user, work, run_id=run_id)


def rules(status=None):
    with connect() as conn:
        rows = conn.execute('SELECT id,name,conditions,metrics,status,decided_by,reason FROM pattern_rules ORDER BY id DESC').fetchall()
    out = [dict(zip(['id', 'name', 'conditions', 'metrics', 'status', 'decided_by', 'reason'], r)) for r in rows]
    for r in out:
        r['conditions'], r['metrics'] = json.loads(r['conditions']), json.loads(r['metrics'])
    return [r for r in out if status in (None, r['status'])]


def decide(rule_id, status, reason, user):
    """Approve, reject or retire a rule. Only an expert can, and the reason is kept."""
    if not allowed(user['role'], 'expert'):
        raise PermissionError('Only an expert can decide on rules')
    if len(reason.strip()) < 10:
        raise ValueError('Give a reason of at least 10 characters')
    before = {'approved': 'proposed', 'rejected': 'proposed', 'retired': 'approved'}[status]
    with connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        changed = conn.execute('UPDATE pattern_rules SET status=?,decided_by=?,decided_at=?,reason=? WHERE id=? AND status=?',
                               [status, user['name'], audit.now(), reason.strip(), rule_id, before]).rowcount
        if not changed:
            raise ValueError(f'Only a {before} rule can be {status}')
        audit.write(conn, user['name'], 'person', f'rule {status}', detail={'rule': rule_id, 'reason': reason.strip()})
