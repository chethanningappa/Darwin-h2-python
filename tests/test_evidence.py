import io
import pandas as pd
import pytest
from pathlib import Path
from app.core import load,score
from app.graph_analytics import investigate

SAMPLE=Path(__file__).resolve().parents[1]/'data/sample_claims.csv'
HEAD='claim_id,claimant_id,provider_id,doctor_id,witness_id,amount,claim_date\n'

def group(n,gap=3,**fixed):
 rows=[dict(claim_id=f'X{i}',claimant_id=f'XC{i}',provider_id='XP',doctor_id=f'XD{i}',witness_id=f'XW{i}',amount=5000+i*100,claim_date=pd.Timestamp('2025-06-01')+pd.Timedelta(days=i*gap)) for i in range(n)]
 return pd.DataFrame([{**r,**{k:(v(i) if callable(v) else v) for k,v in fixed.items()}} for i,r in enumerate(rows)])

def levels(extra):
 d=load(SAMPLE);d=d[d.provider_id!='P_RING']
 r=score(pd.concat([d,extra],ignore_index=True))['claims']
 return {x['risk_level'] for x in r if x['claim_id'].startswith('X')}

def test_hospital_with_one_staff_witness_is_not_flagged():
 assert levels(group(60,doctor_id=lambda i:f'XD{i%8}',witness_id='STAFF'))=={'Low'}

def test_small_ring_with_burst_is_high():
 assert levels(group(4,doctor_id='XD',witness_id='XW'))=={'High'}

def test_steady_one_doctor_clinic_is_not_high():
 assert 'High' not in levels(group(8,gap=30,doctor_id='XD',witness_id='XW'))

def test_ring_with_changing_witnesses_is_no_longer_low():
 assert levels(group(8,doctor_id='XD'))=={'Medium'}

def test_every_high_claim_has_two_kinds_of_evidence():
 for r in score(load(SAMPLE))['claims']:
  if r['risk_level']=='High':assert sum(r[k+'_points']>0 for k in ('links','time','money','policy'))>=2

def test_unrelated_claims_are_not_one_big_cluster():
 r=investigate(load(SAMPLE));top=r['clusters'][0]
 assert r['summary']['candidate_clusters']==1 and top['claim_count']==15

@pytest.mark.parametrize('text',['03/04/2025','03-04-2025','2025-04-03'])
def test_day_first_dates(text):
 assert load(io.StringIO(HEAD+f'1,C,P,D,W,1,{text}\n')).claim_date[0]==pd.Timestamp('2025-04-03')

def test_mixed_date_formats_rejected():
 with pytest.raises(ValueError,match='claim_date'):load(io.StringIO(HEAD+'1,C,P,D,W,1,2025-04-03\n2,C,P,D,W,1,03/04/2025\n'))
