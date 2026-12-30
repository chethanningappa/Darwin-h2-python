"""Claim storage in a local SQLite file, using only Python's standard library."""
import io,os,sqlite3
from contextlib import contextmanager
from pathlib import Path
import pandas as pd
from .core import DATES,ENTITIES,OPTIONAL,load,score
from .privacy import CONTACTS
ROOT=Path(__file__).resolve().parents[1]
LINKED=ENTITIES+['agent_id']+list(CONTACTS)
FIELDS=['claim_id','claimant_id','provider_id','doctor_id','witness_id','amount','claim_date']+OPTIONAL
SCHEMA="""
CREATE TABLE IF NOT EXISTS claims (claim_id TEXT PRIMARY KEY, claimant_id TEXT NOT NULL, provider_id TEXT NOT NULL, doctor_id TEXT NOT NULL, witness_id TEXT NOT NULL, amount REAL NOT NULL, claim_date TEXT NOT NULL, policy_start_date TEXT, diagnosis_code TEXT, procedure_code TEXT);
CREATE TABLE IF NOT EXISTS claim_relationships (claim_id TEXT, entity_type TEXT, entity_id TEXT, PRIMARY KEY(claim_id, entity_type, entity_id));
CREATE INDEX IF NOT EXISTS relationships_by_entity ON claim_relationships(entity_type, entity_id);
CREATE TABLE IF NOT EXISTS fraud_results (claim_id TEXT PRIMARY KEY, risk_score REAL, risk_level TEXT, shared_links INTEGER, signals TEXT);
CREATE TABLE IF NOT EXISTS users (name TEXT PRIMARY KEY, role TEXT NOT NULL, salt BLOB NOT NULL, password BLOB NOT NULL, failed INTEGER NOT NULL DEFAULT 0, locked_until REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS decisions (id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL, reviewer TEXT NOT NULL, at TEXT NOT NULL, risk_score REAL, risk_level TEXT, route TEXT, signals TEXT);
CREATE TABLE IF NOT EXISTS pattern_rules (id INTEGER PRIMARY KEY, name TEXT NOT NULL, conditions TEXT NOT NULL, metrics TEXT NOT NULL, status TEXT NOT NULL, proposed_at TEXT NOT NULL, decided_by TEXT, decided_at TEXT, reason TEXT);
CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY, at TEXT NOT NULL, run_id TEXT NOT NULL, actor TEXT NOT NULL, agent TEXT NOT NULL, action TEXT NOT NULL, claim_id TEXT NOT NULL, status TEXT NOT NULL, detail TEXT NOT NULL, previous_hash TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log BEGIN SELECT RAISE(ABORT,'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log BEGIN SELECT RAISE(ABORT,'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS decisions_no_update BEFORE UPDATE ON decisions BEGIN SELECT RAISE(ABORT,'decisions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS decisions_no_delete BEFORE DELETE ON decisions BEGIN SELECT RAISE(ABORT,'decisions are append-only'); END;
"""
@contextmanager
def connect():
 """Open the database, commit if the block succeeds, roll back if it fails."""
 path=Path(os.getenv('DARWIN_DB') or ROOT/'data/darwin.db');path.parent.mkdir(parents=True,exist_ok=True)
 conn=sqlite3.connect(path,timeout=30)
 try:
  conn.executescript(SCHEMA)
  have={r[1] for r in conn.execute('PRAGMA table_info(claims)')}
  for f in FIELDS:  # Databases made by earlier versions lack the newer columns.
   if f not in have:conn.execute(f'ALTER TABLE claims ADD COLUMN {f} TEXT')
  with conn:yield conn
 finally:conn.close()

def stored_value(row,field):
 value=row.get(field)
 if value is None or pd.isna(value):return '' if field=='witness_id' else None
 if field=='amount':return float(value)
 return value.date().isoformat() if field in ['claim_date']+DATES else str(value)

def save(df,report):
 rows=df.to_dict('records');marks=','.join('?'*len(FIELDS))
 with connect() as conn:
  conn.executemany(f"INSERT OR REPLACE INTO claims ({','.join(FIELDS)}) VALUES ({marks})",[[stored_value(r,f) for f in FIELDS] for r in rows])
  conn.executemany('DELETE FROM claim_relationships WHERE claim_id=?',[[str(r['claim_id'])] for r in rows])
  conn.executemany('INSERT INTO claim_relationships VALUES (?,?,?)',[[str(r['claim_id']),f,str(r[f])] for r in rows for f in LINKED if f in r and not pd.isna(r[f])])
  conn.executemany('INSERT OR REPLACE INTO fraud_results VALUES (?,?,?,?,?)',[[r['claim_id'],r['risk_score'],r['risk_level'],r['shared_links'],', '.join(r['signals'])] for r in report['claims']])
 return len(df)

def related(claim_id):
 with connect() as conn:
  rows=conn.execute("""SELECT r2.claim_id, COUNT(*) AS shared_count FROM claim_relationships r1
JOIN claim_relationships r2 ON r1.entity_type=r2.entity_type AND r1.entity_id=r2.entity_id
WHERE r1.claim_id=? AND r2.claim_id<>? GROUP BY r2.claim_id ORDER BY shared_count DESC, r2.claim_id LIMIT 100""",[claim_id,claim_id]).fetchall()
 return [{'claim_id':a,'shared_entities':b} for a,b in rows]

def history_frame():
 """Read stored claims for comparison."""
 with connect() as conn:
  rows=conn.execute(f"SELECT {','.join(FIELDS)} FROM claims ORDER BY claim_id").fetchall()
 return pd.DataFrame(rows,columns=FIELDS)

def historical_report(incoming):
 """Score incoming claims in context of saved history, avoiding duplicate claim IDs."""
 history=history_frame()
 if history.empty:
  result=score(incoming)
  return {'stored_claims':0,'new_claims':len(incoming),'claims':result['claims'],'shared_history':[],
          'monthly_trend':[],'message':'No saved historical claims. Save a batch first.'}
 old=load(io.StringIO(history.to_csv(index=False)))
 new_ids=set(incoming.claim_id.astype(str))
 old=old[~old.claim_id.astype(str).isin(new_ids)].copy()
 combined=pd.concat([old,incoming],ignore_index=True)
 ranking=score(combined)
 selected=[row for row in ranking['claims'] if row['claim_id'] in new_ids]
 connections=[]
 for row in incoming.to_dict('records'):
  hits=old.copy()
  for field in LINKED:
   if field not in row or field not in hits or pd.isna(row[field]):continue
   matches=hits[(hits[field]==row[field]).fillna(False)]
   for other in matches.to_dict('records'):
    connections.append({'claim_id':str(row['claim_id']),'historical_claim_id':str(other['claim_id']),'shared_type':field,'shared_id':str(row[field])})
 trend=old.assign(month=old.claim_date.dt.strftime('%Y-%m')).groupby('month').size().reset_index(name='claim_count').to_dict('records')
 return {'stored_claims':len(old),'new_claims':len(incoming),'claims':selected,'shared_history':connections[:1000],
         'monthly_trend':trend,'message':'Risk scores were recalculated using current and previously stored claims; not fraud probabilities.'}
