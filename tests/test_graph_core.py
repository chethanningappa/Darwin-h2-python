import io, sqlite3
from pathlib import Path
import pandas as pd
import pytest
from app import documents, graph_engine, pipeline, privacy, store
from app.agents import case
from app.core import load, score
from evaluate_dummy import results, summary

DUMMY = Path(__file__).resolve().parents[1] / 'data/dummy'
USER = {'name': 'ivan', 'role': 'investigator'}
HEAD = 'claim_id,claimant_id,provider_id,doctor_id,amount,claim_date,phone,bank_account,address,agent_id\n'


def people(rows):
    """rows: (phone, bank, address). Each person has their own hospital, doctor and agent."""
    return load(io.StringIO(HEAD + ''.join(f'K{i},C{i},P{i},D{i},{1000 + i},2025-0{i % 9 + 1}-01,{p},{b},{a},A{i}\n' for i, (p, b, a) in enumerate(rows))))


def reasons(d):
    return {c['claim_id']: ' '.join(c['signals']) for c in score(d)['claims']}


def test_dummy_data_fraud_is_flagged_and_lookalikes_are_not():
    x = results(DUMMY); s = summary(x)
    assert s['fraud flagged'] == 109 and s['honest High'] <= 1
    for name in ('honest: family', 'honest: regular patient', 'honest: bus accident', 'honest: costly treatment'):
        assert (x[x.scenario == name].risk_level == 'Low').all()

def test_later_claims_join_a_saved_group():
    d = load(DUMMY / 'claims.csv'); store.save(d, score(d))
    r = pipeline.run(load(DUMMY / 'new_claims.csv'), USER)
    key = pd.read_csv(DUMMY / 'new_claims_answer_key.csv').set_index('claim_id')
    level = {c['claim_id']: c['risk_level'] for c in r['detect'].output['claims']}
    assert all(level[i] != 'Low' for i in key.index[key.is_fraud == 1])

def test_contact_details_are_scrambled_but_still_match(monkeypatch):
    d = people([('+91 98765-43210', 'sbin 001', 'House 1  Sample-Nagar'), ('9876543210', 'SBIN-001', 'house 1 sample nagar')])
    assert d.phone[0] == d.phone[1] and d.bank_account[0] == d.bank_account[1] and d.address[0] == d.address[1]
    assert '98765' not in d.to_csv() and 'SBIN' not in d.to_csv().upper() and 'nagar' not in d.to_csv().lower()
    assert load(io.StringIO(d.to_csv(index=False))).phone[0] == d.phone[0]
    monkeypatch.setenv('DARWIN_KEY', 'another key')
    assert privacy.scramble('phone', pd.Series(['9876543210'], dtype='string'))[0] != d.phone[0]

def test_strangers_sharing_an_account_count_but_one_household_does_not():
    r = reasons(people([(f'{i}', 'SAME', f'House {i}') for i in range(4)] + [('77', 'FAMILY', 'House 99')] * 4))
    assert 'share one bank account' in r['K0'] and r['K4'] == ''

def test_chain_needs_different_homes_and_two_kinds_of_link():
    r = reasons(people([('1', 'A', 'h1'), ('1', 'B', 'h2'), ('2', 'B', 'h3'), ('2', 'C', 'h4'), ('9', 'Z', 'h9')]))
    assert 'chain of 4 people' in r['K0'] and 'chain' in r['K3'] and r['K4'] == ''

def test_case_shows_the_far_end_of_a_chain():
    r = pipeline.run(load(DUMMY / 'claims.csv'), USER)
    key = pd.read_csv(DUMMY / 'answer_key.csv').set_index('claim_id')
    ring = set(key.index[key.group == 'CHAIN1'])
    longest = 0
    for cid in ring:
        out = r['cases'][cid].output
        assert {p[-1][1] for p in out['paths']} == ring - {cid} and all(case.verify(f, r['detect'].output['data']) for f in out['facts'])
        assert 'bank account' in out['checks'][0] and not any('witness' in c for c in out['checks'])
        longest = max(longest, *(len(p) for p in out['paths']))
    assert longest == 13

def test_saved_databases_from_v2_still_open(tmp_path, monkeypatch):
    path = tmp_path / 'old.db'; monkeypatch.setenv('DARWIN_DB', str(path))
    with sqlite3.connect(path) as c:
        c.execute('CREATE TABLE claims (claim_id TEXT PRIMARY KEY, claimant_id TEXT NOT NULL, provider_id TEXT NOT NULL, doctor_id TEXT NOT NULL, witness_id TEXT NOT NULL, amount REAL NOT NULL, claim_date TEXT NOT NULL, policy_start_date TEXT, diagnosis_code TEXT, procedure_code TEXT)')
        c.execute("INSERT INTO claims VALUES ('OLD','C1','P1','D1','W1',5,'2025-01-01',NULL,NULL,NULL)")
    d = people([('1', 'A', 'h1')]); store.save(d, score(d))
    back = pipeline.saved_claims().set_index('claim_id')
    assert set(back.index) == {'OLD', 'K0'} and back.bank_account['K0'] == d.bank_account[0] and pd.isna(back.witness_id['K0'])

def test_scanned_form_is_read_or_handed_over():
    r = documents.run('scan.pdf', (DUMMY / 'documents/10_scanned.pdf').read_bytes(), load(DUMMY / 'claims.csv'), USER)
    if r.status == 'done':
        assert 'scan' in r.output['problems'][0] and r.output['differences'] == []
    else:
        assert 'could not be read' in r.reason

# Neo4j: a stand-in driver, so no server is involved.
class Session:
    def __init__(self, answers): self.answers, self.sent = answers, []
    def __enter__(self): return self
    def __exit__(self, *a): pass
    def run(self, query, **p):
        self.sent.append((query, p)); found = self.answers.get(query, [])
        if isinstance(found, Exception): raise found
        return type('Rows', (list,), {'consume': lambda s: None})(found)
    def execute_write(self, work): work(self)

def neo(answers):
    s = Session(answers)
    return graph_engine.Graph(type('Driver', (), {'session': lambda self: s})()), s

def test_neo4j_answers_are_used_when_they_match():
    d = people([('1', 'SAME', 'h1'), ('2', 'SAME', 'h2')])
    mine = graph_engine.shared_contacts(d)[0]
    g, s = neo({graph_engine.SHARED: [{'label': 'BankAccount', 'value': mine['value'], 'claimants': ['C1', 'C0']}],
                graph_engine.PATHS: [{'path': [['Claim', 'K0'], ['Claimant', 'C0'], ['BankAccount', mine['value']], ['Claimant', 'C1'], ['Claim', 'K1']]}]})
    g.load(d)
    assert g.shared() == [mine] and g.name == 'Neo4j'
    assert g.paths('K0', ['K1'])[0][-1] == ('Claim', 'K1')
    plain = graph_engine.Graph(); plain.load(d)
    assert plain.paths('K0', ['K1']) == g.paths('K0', ['K1'])
    rows = next(p['rows'] for q, p in s.sent if q == graph_engine.CLAIMS)
    assert rows[0]['witness_id'] is None and rows[0]['claim_date'] == '2025-01-01'

@pytest.mark.parametrize('answer', [[], RuntimeError('down')])
def test_neo4j_wrong_or_broken_falls_back_and_says_so(answer):
    d = people([('1', 'SAME', 'h1'), ('2', 'SAME', 'h2')])
    g, _ = neo({graph_engine.SHARED: answer}); g.load(d)
    assert len(g.shared()) == 1 and g.name == 'Built-in graph' and 'not being used' in g.warning

def test_unreachable_neo4j_does_not_stop_darwin(monkeypatch):
    for k, v in (('URI', 'bolt://127.0.0.1:1'), ('USER', 'x'), ('PASSWORD', 'x')): monkeypatch.setenv('NEO4J_' + k, v)
    r = pipeline.run(load(DUMMY / 'claims.csv'), USER)
    assert r['detect'].status == 'done' and r['graph'].warning
