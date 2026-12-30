import io
from pathlib import Path
import pandas as pd
import pytest
from app.core import load,score
from evaluate import evaluate

SAMPLE=Path(__file__).resolve().parents[1]/'data/sample_claims.csv'
HEAD='claim_id,claimant_id,provider_id,doctor_id,witness_id,amount,claim_date'

def by_id(d):return {r['claim_id']:r for r in score(d)['claims']}

def test_large_hospital_is_not_high_risk_but_ring_is():
 d=load(SAMPLE);ring=d[d.provider_id=='P_RING'].claim_id
 hospital=pd.DataFrame([dict(claim_id=f'H{i}',claimant_id=f'HC{i}',provider_id='BIG',doctor_id=f'HD{i%8}',witness_id=f'HW{i}',amount=5000+i*200,claim_date=pd.Timestamp('2025-06-01')) for i in range(60)])
 r=by_id(pd.concat([d,hospital],ignore_index=True))
 # A ring claim with an ordinary amount has one kind of evidence, so it may be Medium.
 assert all(r[c]['risk_level']!='Low' for c in ring)
 assert min(r[c]['risk_score'] for c in ring)>max(r[c]['risk_score'] for c in hospital.claim_id)
 assert not any(r[c]['risk_level']=='High' for c in hospital.claim_id)

def test_optional_column_signals_and_blanks():
 rows=[f'{i},C{i},P{i},D{i},W{i},{1000 if i==0 else 100},2025-03-01,{s},,X1' for i,s in enumerate(['2025-02-20','2025-04-01','2020-01-01','',''])]
 r=by_id(load(io.StringIO(HEAD+',policy_start_date,diagnosis_code,procedure_code\n'+'\n'.join(rows))))
 assert {'Claim within 30 days of policy start','High amount for procedure'}<=set(r['0']['signals'])
 assert 'Claim before policy start' in r['1']['signals']
 assert r['2']['signals']==r['3']['signals']==[]

def test_invalid_policy_date_rejected():
 with pytest.raises(ValueError,match='policy_start_date'):
  load(io.StringIO(HEAD+',policy_start_date\n1,C,P,D,W,100,2025-01-01,nonsense\n'))

def test_evaluate():
 d=load(SAMPLE);known=pd.DataFrame({'claim_id':d.claim_id,'is_fraud':(d.provider_id=='P_RING').astype(int)}).to_csv(index=False)
 r=evaluate(SAMPLE,io.StringIO(known),tops=(15,))
 assert r['matched']==120 and r['top'][0]['fraud_found']==15
 with pytest.raises(ValueError,match='No confirmed fraud'):
  evaluate(SAMPLE,io.StringIO('claim_id,is_fraud\nCLM0001,0\n'))
