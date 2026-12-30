import os
from pathlib import Path
from .core import ENTITIES
ROOT=Path(__file__).resolve().parents[1]
def connect():
 jar=ROOT/'lib/h2.jar'
 if not jar.exists():raise RuntimeError('H2 driver missing: run setup_h2.bat first')
 url=os.getenv('H2_JDBC_URL','jdbc:h2:tcp://localhost:9092/./data/darwin')
 import jaydebeapi
 return jaydebeapi.connect('org.h2.Driver',url,[os.getenv('H2_USER','sa'),os.getenv('H2_PASSWORD','')],str(jar))
def init(conn):
 c=conn.cursor()
 try:
  c.execute('CREATE TABLE IF NOT EXISTS CLAIMS (CLAIM_ID VARCHAR(100) PRIMARY KEY, CLAIMANT_ID VARCHAR(100), PROVIDER_ID VARCHAR(100), DOCTOR_ID VARCHAR(100), WITNESS_ID VARCHAR(100), AMOUNT DOUBLE, CLAIM_DATE DATE)')
  c.execute('CREATE TABLE IF NOT EXISTS CLAIM_RELATIONSHIPS (CLAIM_ID VARCHAR(100), ENTITY_TYPE VARCHAR(40), ENTITY_ID VARCHAR(100), PRIMARY KEY(CLAIM_ID, ENTITY_TYPE, ENTITY_ID))')
  c.execute('CREATE TABLE IF NOT EXISTS FRAUD_RESULTS (CLAIM_ID VARCHAR(100) PRIMARY KEY, RISK_SCORE DOUBLE, RISK_LEVEL VARCHAR(20), SHARED_LINKS INT, SIGNALS VARCHAR(1000))')
  conn.commit()
 finally:c.close()
def save(df,report):
 conn=connect()
 try:
  init(conn);c=conn.cursor()
  try:
   for row in df.to_dict('records'):
    vals=[str(row[k]) for k in ['claim_id','claimant_id','provider_id','doctor_id','witness_id']]+[float(row['amount']),row['claim_date'].date().isoformat()]
    c.execute('MERGE INTO CLAIMS (CLAIM_ID,CLAIMANT_ID,PROVIDER_ID,DOCTOR_ID,WITNESS_ID,AMOUNT,CLAIM_DATE) KEY(CLAIM_ID) VALUES (?,?,?,?,?,?,?)',vals)
    c.execute('DELETE FROM CLAIM_RELATIONSHIPS WHERE CLAIM_ID=?',[str(row['claim_id'])])
    for field in ENTITIES:
     c.execute('INSERT INTO CLAIM_RELATIONSHIPS VALUES (?,?,?)',[str(row['claim_id']),field,str(row[field])])
   for row in report['claims']:
    c.execute('MERGE INTO FRAUD_RESULTS (CLAIM_ID,RISK_SCORE,RISK_LEVEL,SHARED_LINKS,SIGNALS) KEY(CLAIM_ID) VALUES (?,?,?,?,?)',[row['claim_id'],row['risk_score'],row['risk_level'],row['shared_links'],', '.join(row['signals'])])
   conn.commit()
  finally:c.close()
  return len(df)
 except:
  conn.rollback();raise
 finally:conn.close()
def related(claim_id):
 conn=connect()
 try:
  init(conn);c=conn.cursor()
  try:
   c.execute("""SELECT r2.CLAIM_ID, COUNT(*) AS SHARED_COUNT FROM CLAIM_RELATIONSHIPS r1
JOIN CLAIM_RELATIONSHIPS r2 ON r1.ENTITY_TYPE=r2.ENTITY_TYPE AND r1.ENTITY_ID=r2.ENTITY_ID
WHERE r1.CLAIM_ID=? AND r2.CLAIM_ID<>? GROUP BY r2.CLAIM_ID ORDER BY SHARED_COUNT DESC LIMIT 100""",[claim_id,claim_id])
   return [{'claim_id':str(a),'shared_entities':int(b)} for a,b in c.fetchall()]
  finally:c.close()
 finally:conn.close()


def history_frame():
 """Read stored claims for comparison; no credentials or PII leave local H2."""
 import pandas as pd
 conn=connect()
 try:
  init(conn);c=conn.cursor()
  try:
   c.execute('SELECT CLAIM_ID, CLAIMANT_ID, PROVIDER_ID, DOCTOR_ID, WITNESS_ID, AMOUNT, CLAIM_DATE FROM CLAIMS ORDER BY CLAIM_ID')
   rows=c.fetchall()
   return pd.DataFrame([tuple(str(x) if i in (0,1,2,3,4,6) else float(x) for i,x in enumerate(row)) for row in rows],columns=['claim_id','claimant_id','provider_id','doctor_id','witness_id','amount','claim_date'])
  finally:c.close()
 finally:conn.close()

def historical_report(incoming):
 """Score incoming claims in context of H2 history, avoiding duplicate claim IDs."""
 import pandas as pd
 from .core import load,score,ENTITIES
 history=history_frame()
 if history.empty:
  result=score(incoming)
  return {'stored_claims':0,'new_claims':len(incoming),'claims':result['claims'],'shared_history':[],
          'monthly_trend':[],'message':'No saved historical claims. Save a batch to H2 first.'}
 old=load(__import__('io').StringIO(history.to_csv(index=False)))
 new_ids=set(incoming.claim_id.astype(str))
 old=old[~old.claim_id.astype(str).isin(new_ids)].copy()
 combined=pd.concat([old,incoming],ignore_index=True)
 ranking=score(combined)
 selected=[row for row in ranking['claims'] if row['claim_id'] in new_ids]
 connections=[]
 for row in incoming.to_dict('records'):
  hits=old.copy()
  for field in ENTITIES:
   matches=hits[hits[field]==row[field]]
   for other in matches.to_dict('records'):
    connections.append({'claim_id':str(row['claim_id']),'historical_claim_id':str(other['claim_id']),'shared_type':field,'shared_id':str(row[field])})
 trend=old.assign(month=old.claim_date.dt.strftime('%Y-%m')).groupby('month').size().reset_index(name='claim_count').to_dict('records')
 return {'stored_claims':len(old),'new_claims':len(incoming),'claims':selected,'shared_history':connections[:1000],
         'monthly_trend':trend,'message':'Risk scores were recalculated using current and previously stored claims; not fraud probabilities.'}
