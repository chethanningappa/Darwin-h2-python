import io
import pytest
from app import store
from app.core import load,score

HEAD='claim_id,claimant_id,provider_id,doctor_id,witness_id,amount,claim_date'

@pytest.fixture(autouse=True)
def database(tmp_path,monkeypatch):monkeypatch.setenv('DARWIN_DB',str(tmp_path/'test.db'))

def claims(*rows,extra=''):return load(io.StringIO(HEAD+extra+'\n'+'\n'.join(rows)))

def test_save_find_and_compare():
 d=claims('A,C1,P1,D1,W1,100,2025-01-01','B,C2,P1,D1,W2,200,2025-02-01','C,C3,P3,D3,W3,300,2025-02-01')
 assert store.save(d,score(d))==3
 assert store.related('A')==[{'claim_id':'B','shared_entities':2}]
 r=store.historical_report(claims('A,C1,P1,D1,W1,100,2025-01-01','N,C9,P3,D9,W9,50,2025-03-01'))
 assert r['stored_claims']==2
 assert {(x['claim_id'],x['historical_claim_id']) for x in r['shared_history']}=={('A','B'),('N','C')}

def test_resaving_replaces_claim():
 for provider in ('P1','P2'):
  d=claims(f'A,C1,{provider},D1,W1,100,2025-01-01');store.save(d,score(d))
 h=store.history_frame()
 assert len(h)==1 and h.provider_id[0]=='P2'

def test_optional_columns_round_trip():
 d=claims('A,C1,P1,D1,W1,100,2025-01-01,2024-12-20,DX,007','B,C2,P2,D2,W2,100,2025-01-01,,,',extra=',policy_start_date,diagnosis_code,procedure_code')
 store.save(d,score(d));h=store.history_frame()
 assert h.loc[0,['policy_start_date','diagnosis_code','procedure_code']].tolist()==['2024-12-20','DX','007']
 assert h.loc[1,['policy_start_date','diagnosis_code','procedure_code']].isna().all()

def test_failed_save_changes_nothing():
 d=claims('A,C1,P1,D1,W1,100,2025-01-01')
 with pytest.raises(KeyError):store.save(d,{'claims':[{}]})
 assert store.history_frame().empty
