"""Synthetic stress test: honest hospitals and clinics plus four kinds of planted ring.
python benchmark.py   (invented data: useful for catching mistakes, NOT proof of real accuracy)"""
import numpy as np,pandas as pd

def world(seed):
 r=np.random.default_rng(seed);rows=[]
 def add(kind,p,doc,wit,day,amount,person=None):
  i=len(rows);rows.append(dict(claim_id=f'K{i}',claimant_id=person or f'C{i}',provider_id=p,doctor_id=doc,witness_id=wit,amount=round(float(amount),2),claim_date=pd.Timestamp('2025-01-01')+pd.Timedelta(days=int(day)),kind=kind))
 def day():return r.integers(0,365)
 def pay(scale):return scale*r.lognormal(0,.5)
 for h in range(3):
  docs,wits=r.integers(8,13),r.integers(1,4)
  for _ in range(r.integers(100,151)):add('large hospital',f'H{h}',f'H{h}D{r.integers(docs)}',f'H{h}W{r.integers(wits)}',day(),pay(20000))
 for m in range(10):
  docs=r.integers(3,6)
  for _ in range(r.integers(15,31)):add('medium hospital',f'M{m}',f'M{m}D{r.integers(docs)}',f'W{r.integers(150)}',day(),pay(12000))
 for s in range(25):
  staff=r.random()<.5
  for _ in range(r.integers(3,9)):add('small clinic',f'S{s}',f'S{s}D',f'S{s}W' if staff else f'W{r.integers(150)}',day(),pay(8000))
 for t in range(8):
  for k in range(8):add('regular patient',f'M{t}',f'M{t}D0',f'W{r.integers(150)}',10+k*40,pay(6000),f'REG{t}')
 start=r.integers(0,300,4)
 for k in range(8):
  add('RING fixed trio','R1','R1D','R1W',day(),pay(40000))
  add('RING inside hospital','H0','H0DX','H0WX',day(),pay(20000))
  add('RING changing witness','R3','R3D',f'W{r.integers(150)}',start[2]+r.integers(0,21),pay(25000))
  add('RING repeat claimant','M9','M9D1',f'W{r.integers(150)}',start[3]+r.integers(0,28),pay(40000),'RC')
 d=pd.DataFrame(rows);return d.drop(columns='kind'),d.set_index('claim_id').kind

def run(score,seeds=range(200,220)):
 out=[]
 for s in seeds:
  d,kind=world(s);x=pd.DataFrame(score(d)['claims']);x['kind']=x.claim_id.map(kind);x['fraud']=x.kind.str.startswith('RING')
  row={'precision top 32':x.head(32).fraud.mean(),'found in top 50':x.head(50).fraud.sum()/32,'honest claims High':((x.risk_level=='High')&~x.fraud).sum(),'honest claims':(~x.fraud).sum()}
  for k,g in x[x.fraud].groupby('kind'):row[k+' High or Medium']=(g.risk_level!='Low').mean()
  for k,g in x[~x.fraud].groupby('kind'):row[k+' High or Medium']=(g.risk_level!='Low').mean()
  out.append(row)
 return pd.DataFrame(out).mean().round(3)

if __name__=='__main__':
 from app.core import score
 print(run(score).to_string())
