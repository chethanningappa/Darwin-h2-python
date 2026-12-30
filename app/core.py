import pandas as pd,numpy as np,networkx as nx
from sklearn.ensemble import IsolationForest
COLS=['claim_id','claimant_id','provider_id','doctor_id','witness_id','amount','claim_date']
ENTITIES=['claimant_id','provider_id','doctor_id','witness_id']

def load(src):
 d=pd.read_csv(src,dtype={c:'string' for c in COLS if c not in ('amount','claim_date')})
 missing=[c for c in COLS if c not in d]
 if missing:raise ValueError('Missing: '+', '.join(missing))
 if not 1<=len(d)<=100000:raise ValueError('Expected 1 to 100000 claims')
 for c in ['claim_id']+ENTITIES:
  d[c]=d[c].astype('string').str.strip()
  if d[c].isna().any() or d[c].eq('').any():raise ValueError('Invalid '+c)
 if d.claim_id.duplicated().any():raise ValueError('Duplicate claim ID')
 d['amount']=pd.to_numeric(d.amount,errors='coerce')
 if d.amount.isna().any() or not np.isfinite(d.amount).all() or (d.amount<0).any():raise ValueError('Invalid amount')
 d['claim_date']=pd.to_datetime(d.claim_date,errors='coerce')
 if d.claim_date.isna().any():raise ValueError('Invalid date')
 return d

def graph(d):
 g=nx.Graph()
 for row in d.to_dict('records'):
  c='claim:'+str(row['claim_id']);g.add_node(c,kind='claim')
  for field in ENTITIES:
   e=field+':'+str(row[field]);g.add_node(e,kind=field);g.add_edge(c,e)
 return g

def score(d):
 g=graph(d);rows=d.to_dict('records');counts={c:d[c].value_counts().to_dict() for c in ENTITIES}
 sizes={n:len(cc) for cc in nx.connected_components(g) for n in cc}
 x=np.array([[np.log1p(float(row['amount'])),sum(counts[c][row[c]]-1 for c in ENTITIES),sizes['claim:'+str(row['claim_id'])],*[counts[c][row[c]] for c in ENTITIES]] for row in rows])
 anomaly=np.zeros(len(rows))
 if len(rows)>=8 and np.ptp(x,axis=0).max()>0:
  raw=-IsolationForest(n_estimators=100,random_state=42).fit(x).score_samples(x)
  anomaly=(raw-raw.min())/(np.ptp(raw)+1e-9)
 out=[]
 for i,row in enumerate(rows):
  shared=int(x[i,1]);s=round(100*(.65*min(1,shared/12)+.35*float(anomaly[i])),1)
  signals=[]
  if shared>=4:signals.append('Multiple shared entities')
  if counts['provider_id'][row['provider_id']]>=3:signals.append('Repeated provider')
  if counts['witness_id'][row['witness_id']]>=3:signals.append('Repeated witness')
  if anomaly[i]>=.8:signals.append('Unusual pattern')
  out.append(dict(claim_id=str(row['claim_id']),claimant_id=str(row['claimant_id']),provider_id=str(row['provider_id']),amount=float(row['amount']),risk_score=s,risk_level='High' if s>=65 else 'Medium' if s>=35 else 'Low',shared_links=shared,signals=signals))
 out.sort(key=lambda x:x['risk_score'],reverse=True)
 return {'summary':{'claims':len(d),'entities':g.number_of_nodes()-len(d),'graph_edges':g.number_of_edges(),'high_risk_claims':sum(x['risk_level']=='High' for x in out)},'claims':out,'disclaimer':'Scores are heuristic, not calibrated fraud probabilities.'}
