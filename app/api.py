from fastapi import FastAPI,UploadFile,File,HTTPException
from pathlib import Path
import io
from .core import load,score

app=FastAPI(title='Darwin H2 POC')

@app.get('/health')
def health():return {'status':'ok'}

@app.get('/demo')
def demo():return score(load(Path(__file__).resolve().parents[1]/'data/sample_claims.csv'))

@app.post('/analyze')
async def analyze(file:UploadFile=File(...)):
 if not (file.filename or '').lower().endswith('.csv'):raise HTTPException(400,'CSV required')
 b=await file.read(10_000_001)
 if len(b)>10_000_000:raise HTTPException(413,'10MB limit')
 try:return score(load(io.BytesIO(b)))
 except (ValueError,UnicodeError) as e:raise HTTPException(400,str(e))
