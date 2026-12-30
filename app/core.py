import pandas as pd,numpy as np,networkx as nx
from sklearn.ensemble import IsolationForest
from .evidence import collect
from .privacy import CONTACTS,scramble

VERSION='rules 3.0'  # Change this whenever scoring changes; it is written to the log with every run.
COLS=['claim_id','claimant_id','provider_id','doctor_id','witness_id','amount','claim_date']
ENTITIES=['claimant_id','provider_id','doctor_id','witness_id']
REQUIRED=[c for c in COLS if c!='witness_id']
DATES=['policy_start_date','admission_date','discharge_date']
OPTIONAL=DATES+['diagnosis_code','procedure_code','agent_id','policy_id','phone','bank_account','address']

def parse_dates(values,name):
 """Whole column in one format: YYYY-MM-DD, or day first as DD/MM/YYYY or DD-MM-YYYY."""
 for f in ('ISO8601','%d/%m/%Y','%d-%m-%Y'):
  parsed=pd.to_datetime(values,format=f,errors='coerce')
  if not (parsed.isna()&values.notna()).any():return parsed
 raise ValueError(f'Invalid {name}: use YYYY-MM-DD or DD/MM/YYYY for the whole column')

def load(src):
 d=pd.read_csv(src,dtype={c:'string' for c in COLS+OPTIONAL if c!='amount'})
 if 'witness_id' not in d:d['witness_id']=pd.Series(pd.NA,index=d.index,dtype='string')
 missing=[c for c in REQUIRED if c not in d]
 if missing:raise ValueError('Missing: '+', '.join(missing))
 if not 1<=len(d)<=100000:raise ValueError('Expected 1 to 100000 claims')
 for c in ['claim_id','claimant_id','provider_id','doctor_id']:
  d[c]=d[c].astype('string').str.strip()
  if d[c].isna().any() or d[c].eq('').any():raise ValueError('Invalid '+c)
 if d.claim_id.duplicated().any():raise ValueError('Duplicate claim ID')
 d['amount']=pd.to_numeric(d.amount,errors='coerce')
 if d.amount.isna().any() or not np.isfinite(d.amount).all() or (d.amount<0).any():raise ValueError('Invalid amount')
 d['claim_date']=parse_dates(d.claim_date.str.strip(),'claim_date')
 if d.claim_date.isna().any():raise ValueError('Invalid claim_date: blank value')
 for c in ['witness_id']+OPTIONAL:
  if c in d:
   d[c]=d[c].astype('string')
   d[c]=d[c].str.strip();d[c]=d[c].mask(d[c].eq(''))
 for c in DATES:
  if c in d:d[c]=parse_dates(d[c],c)
 if {'admission_date','discharge_date'}<=set(d) and (d.discharge_date<d.admission_date).any():raise ValueError('A discharge_date is before its admission_date')
 for c in CONTACTS:
  if c in d:d[c]=scramble(c,d[c])
 return d

def graph(d):
 g=nx.Graph()
 for row in d.to_dict('records'):
  c='claim:'+str(row['claim_id']);g.add_node(c,kind='claim')
  for field in ENTITIES:
   if pd.isna(row[field]):continue
   e=field+':'+str(row[field]);g.add_node(e,kind=field);g.add_edge(c,e)
 return g

def score(d,shared=None):
 """shared: contact details used by several people, from the claims graph. Worked out here if not given."""
 g=graph(d);rows=d.to_dict('records')
 used=np.column_stack([d[c].map(d[c].value_counts()).fillna(1).to_numpy(dtype=float) for c in ENTITIES])
 sizes={n:len(cc) for cc in nx.connected_components(g) for n in cc}
 x=np.column_stack([np.log1p(d.amount.to_numpy(dtype=float)),(used-1).sum(axis=1),[sizes['claim:'+str(c)] for c in d.claim_id],used])
 anomaly=np.zeros(len(rows))
 if len(rows)>=8 and np.ptp(x,axis=0).max()>0:
  raw=-IsolationForest(n_estimators=100,random_state=42).fit(x).score_samples(x)
  anomaly=(raw-raw.min())/(np.ptp(raw)+1e-9)
 ev=collect(d,shared);out=[]
 for i,row in enumerate(rows):
  parts={k:round(float(v[i]),1) for k,v in ev.points.items()}
  s=round(min(100,sum(parts.values())+10*float(anomaly[i])),1)
  signals=ev.reasons[i]+(['Unusual pattern'] if anomaly[i]>=.8 else [])
  out.append(dict(claim_id=str(row['claim_id']),claimant_id=str(row['claimant_id']),provider_id=str(row['provider_id']),amount=float(row['amount']),risk_score=s,risk_level='High' if s>=65 else 'Medium' if s>=35 else 'Low',shared_links=int(x[i,1]),signals=signals,linked_group=ev.groups.get(i,[]),**{k+'_points':v for k,v in parts.items()},anomaly_points=round(10*float(anomaly[i]),1)))
 out.sort(key=lambda x:x['risk_score'],reverse=True)
 return {'summary':{'claims':len(d),'entities':g.number_of_nodes()-len(d),'graph_edges':g.number_of_edges(),'high_risk_claims':sum(x['risk_level']=='High' for x in out)},'claims':out,'disclaimer':'Scores are heuristic, not calibrated fraud probabilities.'}
