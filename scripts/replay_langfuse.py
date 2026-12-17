"""Replay local protobuf spans after stopping the AI stack. Standard library only apart from dotenv."""
import os, base64, urllib.request, urllib.error, argparse
from urllib.parse import urlsplit
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--limit',type=int,default=200);p.add_argument('--dry-run',action='store_true');a=p.parse_args()
    host=os.getenv('LANGFUSE_HOST','http://127.0.0.1:3000').rstrip('/')
    if urlsplit(host).scheme!='http' or urlsplit(host).hostname not in ('127.0.0.1','localhost') or urlsplit(host).username:raise SystemExit('Only local Langfuse is permitted')
    root=Path(os.getenv('RAGOPS_DATA','runtime'))/'traces'; files=sorted(root.glob('*.pb'),key=lambda f:f.stat().st_mtime)[-a.limit:]
    print(f'{len(files)} local span payloads queued');
    if a.dry_run:raise SystemExit(0)
    pk,sk=os.getenv('LANGFUSE_PUBLIC_KEY'),os.getenv('LANGFUSE_SECRET_KEY')
    if not pk or not sk:raise SystemExit('Set keys from your local Langfuse project in .env')
    auth=base64.b64encode(f'{pk}:{sk}'.encode()).decode(); sent=0
    for f in files:
        marker=f.with_suffix('.sent')
        if marker.exists():continue
        req=urllib.request.Request(host+'/api/public/otel/v1/traces',data=f.read_bytes(),headers={'Authorization':'Basic '+auth,'Content-Type':'application/x-protobuf','x-langfuse-ingestion-version':'4'},method='POST')
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=15) as res:
            if not 200<=res.status<300:raise RuntimeError(res.status)
        marker.touch(); sent+=1
    print('Accepted HTTP submissions:',sent,'; verify trace display in Langfuse UI (asynchronous ingestion).')
