import os, re, time, uuid, logging, json, threading
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from .production import install_guard
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import Response, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from . import config, events
from .retrieval import Index, QdrantStore, Models
from .llm import Groq, ProviderError
from .intent import predict
from .telemetry import stage, traces, REQUEST,LATENCY,CACHE,DOCS,ABSTAIN,LOG
ROOT=Path(__file__).resolve().parents[1]
logging.basicConfig(level=logging.INFO,format='%(message)s')
class Query(BaseModel):
    question:str=Field(min_length=2,max_length=1000)
    strategy:Literal['sparse','dense','hybrid']='hybrid'
    top_k:int=Field(default=4,ge=1,le=8)
    rerank:bool=False
    source:str|None=None
    history:list[str]=Field(default_factory=list,max_length=4)
    rewrite:bool=False
    fault:Literal['slow','bad_retrieval','provider_error']|None=None
class Feedback(BaseModel):
    label:Literal['helpful','unhelpful','deployment','security','observability']
class Engine:
    def __init__(self,index,groq): self.index=index; self.groq=groq; self.lock=threading.RLock(); self.cache=OrderedDict()
    def ask(self,q):
        if q.fault and not config.flag('ENABLE_FAULTS'): raise HTTPException(403,'Enable ENABLE_FAULTS for local incident tests')
        start=time.perf_counter(); status='error'; id_=uuid.uuid4().hex
        with self.lock, stage('rag.request',{'rag.strategy':q.strategy,'rag.rerank':q.rerank}) as root:
            tid=f'{root.get_span_context().trace_id:032x}'; root.set_attribute('langfuse.trace.name','rag.request')
            try:
                if q.fault=='slow': time.sleep(1.2)
                if q.fault=='provider_error': raise ProviderError('Simulated provider failure')
                key=(self.index.revision, "prompt-v1", q.question,q.strategy,q.top_k,q.rerank,q.source,tuple(q.history) if q.rewrite else (),q.rewrite,self.groq.available,config.MODEL)
                cached=not q.fault and key in self.cache
                CACHE.labels('hit' if cached else 'miss').inc()
                if cached:
                    with stage('cache.hit'): result=dict(self.cache[key]); self.cache.move_to_end(key)
                else:
                    search=q.question
                    if q.rewrite and q.history and self.groq.available: search=self.groq.rewrite(q.question,[s[:500] for s in q.history])
                    with stage('retrieval'):
                        rows=self.index.retrieve(search,q.strategy,q.top_k,q.rerank,q.source,q.fault,stage)
                    with stage('context.assembly'):
                        # Bound prompt context in characters; preserve page/chunk citations.
                        used=[]; length=0
                        for row in rows:
                            if length+len(row['text'])>10000: break
                            if any(row['text']==x['text'] for x in used): continue
                            used.append(row); length+=len(row['text'])
                    mode='groq' if self.groq.available else 'extractive'; usage={}
                    if not used: answer='INSUFFICIENT_EVIDENCE'
                    elif self.groq.available: answer,usage=self.groq.answer(q.question,used)
                    elif config.flag('ALLOW_EXTRACTIVE',True):
                        # Offline baseline displays a retrieved passage, not generated text.
                        answer=used[0]['text']+' [1]'
                    else: raise ProviderError('GROQ_API_KEY required')
                    with stage('output.validation'):
                        refs=[int(x) for x in re.findall(r'\[(\d+)\]',answer)]
                        abstain=not used or 'INSUFFICIENT_EVIDENCE' in answer or not refs or any(x<1 or x>len(used) for x in refs)
                        if abstain: answer='Insufficient evidence to provide a cited answer.'
                        citations=[dict(number=i+1,source=r['source'],page=r['page'],chunk_id=r['id'],text=r['text'],score=r['score'],rerank_score=r.get('rerank_score')) for i,r in enumerate(used)]
                        result={'answer':answer,'citations':citations,'cited_numbers':sorted(set(refs)) if not abstain else [],'abstained':abstain,'mode':mode,'usage':usage,'search_query':search,'strategy':q.strategy,'rerank':q.rerank}
                    if not q.fault and not abstain:
                        self.cache[key]=result
                        if len(self.cache)>64:self.cache.popitem(last=False)
                if result['abstained']: ABSTAIN.inc()
                status='abstained' if result['abstained'] else 'ok'; elapsed=time.perf_counter()-start
                event={'trace_id':tid,'strategy':q.strategy,'status':status,'latency_ms':round(elapsed*1000,2),'query_length':len(q.question.split()),'retrieved':len(result['citations']),'top_score':result['citations'][0]['score'] if result['citations'] else 0,'intent':predict(q.question),'cache_hit':cached,'tokens':0 if cached else int(result['usage'].get('total_tokens',0)),'mode':result['mode'],'fault':q.fault}
                events.add(id_,event)
                root.set_attribute('rag.retrieved',event['retrieved']); root.set_attribute('rag.cache_hit',cached)
                if config.flag('TRACE_CONTENT'): root.set_attribute('langfuse.observation.input',q.question); root.set_attribute('langfuse.observation.output',result['answer'])
                return dict(result,request_id=id_,trace_id=tid,latency_ms=event['latency_ms'],cache_hit=cached,intent=event['intent'])
            except ProviderError as e:
                events.add(id_,{'trace_id':tid,'strategy':q.strategy,'status':'error','latency_ms':round((time.perf_counter()-start)*1000,2),'query_length':len(q.question.split()),'retrieved':0,'top_score':0,'intent':predict(q.question),'cache_hit':False,'tokens':0,'fault':q.fault})
                raise HTTPException(502,str(e)) from None
            finally:
                REQUEST.labels(q.strategy,status).inc(); LATENCY.labels(q.strategy).observe(time.perf_counter()-start)
                LOG.info(json.dumps({'event':'rag.request','trace_id':tid,'strategy':q.strategy,'status':status,'ms':round((time.perf_counter()-start)*1000,2)}))

def create_app(factory=None):
    @asynccontextmanager
    async def lifespan(app):
        if config.flag('RAGOPS_PRODUCTION'):
            if not os.getenv('GROQ_API_KEY','').strip() or any(config.flag(k) for k in ('ENABLE_FAULTS','ALLOW_EXTRACTIVE','TRACE_CONTENT')):
                raise RuntimeError('Production requires Groq and disabled faults, fallback and trace content')
        app.state.engine=factory() if factory else Engine(Index(QdrantStore(),Models()),Groq())
        DOCS.set(len(app.state.engine.index.rows))
        yield
        app.state.engine.index.store.close(); app.state.engine.groq.close()
    api=FastAPI(title='RAGOps Reliability Lab',version='1.0.0',lifespan=lifespan)
    if config.flag('RAGOPS_PRODUCTION'):
        install_guard(api)
    @api.exception_handler(Exception)
    async def unexpected(request,exc):
        LOG.error('request failed: %s', type(exc).__name__)
        return JSONResponse(status_code=503,content={'detail':'Local operation failed. Check vector storage, model downloads and server logs.'})
    def eng(): return api.state.engine
    @api.get('/api/health')
    def health(): return {'status':'ok','groq_configured':eng().groq.available,'chunks':len(eng().index.rows),'storage':'qdrant','faults_enabled':config.flag('ENABLE_FAULTS')}
    @api.get('/api/documents')
    def docs(): return eng().index.docs()
    @api.post('/api/documents')
    def upload(file:UploadFile=File(...),chunk_size:int=Form(180),overlap:int=Form(35)):
        try:
            with stage('ingestion'):
                result=eng().index.ingest(file.filename or 'file.txt',file.file.read(5*1024*1024+1),chunk_size,overlap); DOCS.set(len(eng().index.rows)); return result
        except (ValueError,UnicodeError) as e: raise HTTPException(400,str(e)) from None
        finally: file.file.close()
    @api.post('/api/seed')
    def seed():
        with stage('ingestion.seed'):
            result=[eng().index.ingest(p.name,p.read_bytes()) for p in sorted((ROOT/'data'/'seed').glob('*.md'))]; DOCS.set(len(eng().index.rows)); return result
    @api.delete('/api/documents/{doc}')
    def delete(doc:str):
        n=eng().index.delete(doc); DOCS.set(len(eng().index.rows)); return {'deleted_chunks':n}
    @api.post('/api/chat')
    def chat(q:Query): return eng().ask(q)
    @api.post('/api/retrieve')
    def retrieve(q:Query):
        if q.fault and not config.flag('ENABLE_FAULTS'):raise HTTPException(403,'Faults disabled')
        start=time.perf_counter()
        with stage('experiment.retrieve'):
            rows=eng().index.retrieve(q.question,q.strategy,q.top_k,q.rerank,q.source,q.fault,stage)
        return {'results':rows,'latency_ms':round((time.perf_counter()-start)*1000,2)}
    @api.get('/api/events')
    def event_list(limit:int=100):return events.read(max(1,min(limit,500)))
    @api.post('/api/feedback/{id_}')
    def feedback(id_:str,f:Feedback):
        if not events.feedback(id_,f.label):raise HTTPException(404,'Unknown request')
        return {'ok':True}
    @api.get('/api/traces')
    def trace_list():return traces()
    @api.get('/api/reports')
    def report_list():return [p.name for p in sorted((config.DATA/'reports').glob('*')) if p.suffix in ('.json','.html')]
    @api.get('/api/reports/{name}')
    def report(name:str):
        if not re.fullmatch(r'[a-zA-Z0-9_.-]+\.(json|html)',name):raise HTTPException(404)
        p=config.DATA/'reports'/name
        if not p.is_file():raise HTTPException(404)
        return FileResponse(p,headers={'Content-Security-Policy':"sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:;"} if p.suffix=='.html' else None)
    @api.get('/metrics')
    def metrics():return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)
    dist=ROOT/'frontend'/'dist'
    if (dist/'index.html').exists():
        api.mount('/assets',StaticFiles(directory=dist/'assets'),name='assets')
        @api.get('/')
        def home():return FileResponse(dist/'index.html')
    return api
app=create_app()
