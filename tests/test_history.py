import io
from app.core import load
from app import h2_store

def test_historical_no_db(monkeypatch):
 monkeypatch.setattr(h2_store,'history_frame',lambda: __import__('pandas').DataFrame())
 d=load(io.StringIO('claim_id,claimant_id,provider_id,doctor_id,witness_id,amount,claim_date\nN1,C1,P1,D1,W1,100,2026-01-01\n'))
 result=h2_store.historical_report(d)
 assert result['stored_claims']==0 and result['new_claims']==1

def test_historical_links(monkeypatch):
 import pandas as pd
 old=pd.DataFrame([dict(claim_id='OLD1',claimant_id='C0',provider_id='P1',doctor_id='D0',witness_id='W0',amount=500,claim_date='2025-01-01')])
 monkeypatch.setattr(h2_store,'history_frame',lambda:old)
 d=load(io.StringIO('claim_id,claimant_id,provider_id,doctor_id,witness_id,amount,claim_date\nNEW1,C1,P1,D1,W1,100,2026-01-01\n'))
 result=h2_store.historical_report(d)
 assert result['stored_claims']==1 and any(x['shared_type']=='provider_id' for x in result['shared_history'])
