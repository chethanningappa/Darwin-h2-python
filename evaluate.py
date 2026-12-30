"""Check the ranking against known outcomes: python evaluate.py claims.csv outcomes.csv"""
import sys
import pandas as pd
from app.core import load,score

def evaluate(claims,outcomes,tops=(50,100)):
 ranked=pd.DataFrame(score(load(claims))['claims'])
 known=pd.read_csv(outcomes,dtype={'claim_id':'string'})
 if not {'claim_id','is_fraud'}<=set(known):raise ValueError('Outcomes need claim_id and is_fraud columns')
 known['claim_id']=known.claim_id.str.strip()
 if known.claim_id.duplicated().any():raise ValueError('Duplicate claim ID in outcomes')
 if not known.is_fraud.isin([0,1]).all():raise ValueError('is_fraud must be 1 or 0')
 df=ranked.merge(known,on='claim_id')
 total=int(df.is_fraud.sum())
 if not total:raise ValueError('No confirmed fraud among the matched claims')
 rows=[]
 for k in sorted({min(k,len(df)) for k in tops}):
  found=int(df.head(k).is_fraud.sum())
  rows.append({'top':k,'fraud_found':found,'precision':found/k,'recall':found/total})
 return {'claims':len(ranked),'matched':len(df),'fraud_rate':total/len(df),'top':rows}

if __name__=='__main__':
 if len(sys.argv)!=3:sys.exit(__doc__)
 try:r=evaluate(sys.argv[1],sys.argv[2])
 except (ValueError,OSError) as e:sys.exit(f'Error: {e}')
 print(f"{r['matched']} of {r['claims']} claims have outcomes; overall fraud rate {r['fraud_rate']:.1%}")
 for t in r['top']:
  print(f"Top {t['top']}: {t['precision']:.1%} were fraud, catching {t['recall']:.1%} of all fraud")
