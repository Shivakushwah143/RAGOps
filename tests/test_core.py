import os,tempfile
os.environ['RAGOPS_DATA']=tempfile.mkdtemp(prefix='ragops-tests-')
os.environ['ENABLE_FAULTS']='true'
os.environ['ALLOW_EXTRACTIVE']='true'
import pytest
from fastapi.testclient import TestClient
from app.retrieval import Index,bm25,rrf,chunk_pages
from app.main import Engine,create_app
from app.intent import predict
from app.telemetry import traces
class Store:
    """In-memory adapter for dependency-free tests; not Qdrant."""
    def __init__(self):self.data={}
    def rows(self):return list(self.data.values())
    def upsert(self,rows,vectors):self.data.update({r['id']:r for r in rows})
    def search(self,vector,limit,source=None):return [(r['id'],.5) for r in self.data.values() if not source or r['document']==source][:limit]
    def delete(self,ids):
        for i in ids:self.data.pop(i,None)
    def close(self):pass
class Models:
    def embed(self,texts,query=False):return [[1.0] for _ in texts]
    def rerank(self,q,rows):return [(r,1.0) for r in rows[::-1]]
class Groq:
    available=False
    def close(self):pass
@pytest.fixture
def client():
    with TestClient(create_app(lambda:Engine(Index(Store(),Models()),Groq()))) as c:
        yield c
def upload(c,name='a.txt',text='Kubernetes readiness probes control traffic. Docker containers run applications.'):
    return c.post('/api/documents',files={'file':(name,text.encode(),'text/plain')})
def test_chunking():
    rows=list(chunk_pages([(1,' '.join(map(str,range(100))))],40,10));assert [r[1] for r in rows]==[0,30,60];assert rows[1][2].split()[0]=='30'
def test_bm25_and_rrf():
    rows=[{'id':'a','text':'readiness probe pod'},{'id':'b','text':'database security'}];assert bm25('readiness',rows)[0][0]=='a';assert rrf([('a',1),('b',.2)],[('b',1)])[0][0]=='b'
def test_upload_duplicate_and_delete(client):
    a=upload(client).json();assert a['chunks']==1;assert upload(client).json()['duplicate'];assert len(client.get('/api/documents').json())==1;assert client.delete('/api/documents/'+a['document']).json()['deleted_chunks']==1
@pytest.mark.parametrize('strategy',['dense','sparse','hybrid'])
def test_chat_citations_and_traces(client,strategy):
    assert upload(client).status_code==200
    r=client.post('/api/chat',json={'question':'readiness probe','strategy':strategy}).json();assert r['cited_numbers']==[1];assert r['mode']=='extractive';assert not r['abstained'];t=next(t for t in traces() if t['trace_id']==r['trace_id']);assert any(s['parent_id'] for s in t['spans']);assert any(s['name']=='rag.request' for s in t['spans'])
def test_cache_invalidation(client):
    upload(client);q={'question':'readiness probe','strategy':'sparse'};assert not client.post('/api/chat',json=q).json()['cache_hit'];assert client.post('/api/chat',json=q).json()['cache_hit'];upload(client,'b.txt','Readiness and deployment.');assert not client.post('/api/chat',json=q).json()['cache_hit']
def test_abstain_and_fault(client):
    upload(client);r=client.post('/api/chat',json={'question':'readiness','fault':'bad_retrieval'});assert r.json()['abstained'];assert client.post('/api/chat',json={'question':'test','fault':'provider_error'}).status_code==502
    assert 'ragops_requests_total' in client.get('/metrics').text

def test_document_filter(client):
    a=upload(client).json();upload(client,'b.txt','Readiness safety');r=client.post('/api/retrieve',json={'question':'readiness','source':a['document'],'strategy':'hybrid','rerank':True}).json();assert all(x['document']==a['document'] for x in r['results'])
def test_bad_input(client):
    assert upload(client,'x.exe').status_code==400;assert client.post('/api/chat',json={'question':'x','top_k':99}).status_code==422

def test_intent_and_feedback(client):
    assert predict('trace spans logs')=='observability';upload(client);r=client.post('/api/chat',json={'question':'readiness','strategy':'sparse'}).json();assert client.post('/api/feedback/'+r['request_id'],json={'label':'deployment'}).status_code==200
    assert any(e['feedback']=='deployment' for e in client.get('/api/events').json())
def test_seed(client):assert len(client.post('/api/seed').json())==5
