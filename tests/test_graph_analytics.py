import io
from app.core import load
from app.graph_analytics import investigate

def test_repeated_ring():
 text='claim_id,claimant_id,provider_id,doctor_id,witness_id,amount,claim_date\n'
 for i in range(4):
  text+=f'R{i},C{i},P1,D1,W{i},100,2026-01-01\n'
 d=load(io.StringIO(text));result=investigate(d)
 assert result['summary']['candidate_clusters']==1
 assert result['clusters'][0]['claim_count']==4
 assert result['claims'][0]['graph_signal_score']>0

def test_no_shared_entities():
 text='claim_id,claimant_id,provider_id,doctor_id,witness_id,amount,claim_date\nA,C1,P1,D1,W1,100,2026-01-01\nB,C2,P2,D2,W2,200,2026-01-02\n'
 result=investigate(load(io.StringIO(text)))
 assert result['summary']['candidate_clusters']==0
