import io
from app.core import load,score,graph
from app.viz import figure
CSV='claim_id,claimant_id,provider_id,doctor_id,witness_id,amount,claim_date\n1,C1,P1,D1,W1,100,2025-01-01\n2,C2,P1,D2,W2,200,2025-01-02\n'
def test_score():
 d=load(io.StringIO(CSV));assert score(d)['summary']['claims']==2
 assert graph(d).number_of_edges()==8
def test_graph():
 d=load(io.StringIO(CSV));assert len(figure(d,'1').data)>1
