import os,json
from pathlib import Path
import httpx
from dotenv import load_dotenv
load_dotenv()
ROOT=Path(__file__).resolve().parents[1]
DATA=Path(os.getenv('RAGOPS_DATA','./runtime')).resolve(); REPORT=DATA/'reports'; REPORT.mkdir(parents=True,exist_ok=True)
API=os.getenv('RAGOPS_API','http://127.0.0.1:8000')+'/api'
def call(path,body=None):
    r=httpx.get(API+path,timeout=120,trust_env=False) if body is None else httpx.post(API+path,json=body,timeout=120,trust_env=False)
    r.raise_for_status(); return r.json()
def golden():return json.loads((ROOT/'evaluation'/'golden.json').read_text())
def save(name,data):
    (REPORT/name).write_text(json.dumps(data,indent=2,allow_nan=False)); print('Saved',REPORT/name)
