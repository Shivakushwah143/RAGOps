"""Small-corpus hybrid retrieval: real Qdrant dense search and corpus-level BM25."""
import hashlib, math, re, uuid
from collections import Counter, defaultdict
from threading import RLock
from pathlib import Path
from io import BytesIO
from . import config

def tokens(text):
    return re.findall(r'[a-z0-9]+(?:[-_][a-z0-9]+)*', text.lower())

def chunk_pages(pages, size=180, overlap=35):
    if not 40 <= size <= 350 or not 0 <= overlap < size:
        raise ValueError('invalid chunk size or overlap')
    for page, text in pages:
        words = text.split()
        for start in range(0, len(words), size-overlap):
            end=min(start+size,len(words))
            yield page, start, ' '.join(words[start:end])
            if end==len(words): break

def parse(name, content):
    ext=Path(name).suffix.lower()
    if ext=='.pdf':
        from pypdf import PdfReader
        r=PdfReader(BytesIO(content))
        if r.is_encrypted or len(r.pages)>100: raise ValueError('Encrypted PDFs or PDFs over 100 pages are unsupported')
        return [(i+1,p.extract_text() or '') for i,p in enumerate(r.pages)]
    if ext in ('.txt','.md'): return [(1,content.decode('utf-8'))]
    raise ValueError('Only PDF, Markdown and UTF-8 text are supported')

def bm25(query, rows, limit=20):
    if not rows: return []
    corpus=[Counter(tokens(r['text'])) for r in rows]
    lengths=[sum(d.values()) for d in corpus]; avg=sum(lengths)/len(rows) or 1
    q=set(tokens(query)); df={t:sum(t in d for d in corpus) for t in q}
    scores=[]
    for row, doc, length in zip(rows,corpus,lengths):
        score=0.
        for t in q:
            f=doc[t]; idf=math.log(1+(len(rows)-df[t]+.5)/(df[t]+.5))
            if f: score+=idf*f*2.5/(f+1.5*(.25+.75*length/avg))
        if score>0: scores.append((row['id'],score))
    return sorted(scores,key=lambda x:(-x[1],x[0]))[:limit]

def rrf(*rankings, k=60):
    scores=defaultdict(float)
    for ranking in rankings:
        for i,(id_,_) in enumerate(ranking,1): scores[id_]+=1/(k+i)
    return sorted(scores.items(),key=lambda x:(-x[1],x[0]))

class Models:
    def __init__(self): self._embedding=None; self._rerank=None
    def embed(self, texts, query=False):
        if self._embedding is None:
            from fastembed import TextEmbedding
            self._embedding=TextEmbedding(model_name=config.EMBED,threads=config.THREADS,cache_dir=str(config.DATA/'models'))
        fn=self._embedding.query_embed if query else self._embedding.passage_embed
        return [x.tolist() for x in fn(texts,batch_size=8)]
    def rerank(self, query, rows):
        if self._rerank is None:
            from fastembed.rerank.cross_encoder import TextCrossEncoder
            self._rerank=TextCrossEncoder(model_name=config.RERANK,threads=config.THREADS,cache_dir=str(config.DATA/'models'))
        scores=list(self._rerank.rerank(query,[r['text'] for r in rows],batch_size=4))
        return sorted(zip(rows,map(float,scores)),key=lambda x:-x[1])

class QdrantStore:
    def __init__(self):
        import os
        from qdrant_client import QdrantClient, models
        self.m=models; url=os.getenv('QDRANT_URL','')
        self.client=QdrantClient(url=url,timeout=15) if url else QdrantClient(path=str(config.DATA/'qdrant'),force_disable_check_same_thread=True)
        self.collection='ragops_'+hashlib.sha256(config.EMBED.encode()).hexdigest()[:12]
        if not self.client.collection_exists(self.collection):
            if config.EMBED!='BAAI/bge-small-en-v1.5': raise ValueError('This collection supports the 384-dimension BGE-small model only')
            self.client.create_collection(self.collection,vectors_config=models.VectorParams(size=384,distance=models.Distance.COSINE))
    def rows(self):
        rows=[]; offset=None
        while True:
            points,offset=self.client.scroll(self.collection,limit=128,offset=offset,with_payload=True,with_vectors=False)
            rows.extend(dict(p.payload,id=str(p.id)) for p in points)
            if offset is None: return rows
    def upsert(self, rows, vectors):
        self.client.upsert(self.collection,[self.m.PointStruct(id=r['id'],vector=v,payload=r) for r,v in zip(rows,vectors)],wait=True)
    def search(self, vector, limit, source=None):
        f=self.m.Filter(must=[self.m.FieldCondition(key='document',match=self.m.MatchValue(value=source))]) if source else None
        hits=self.client.query_points(self.collection,query=vector,query_filter=f,limit=limit,with_payload=False).points
        return [(str(p.id),float(p.score)) for p in hits]
    def delete(self, ids):
        if ids:self.client.delete(self.collection,points_selector=self.m.PointIdsList(points=ids),wait=True)
    def close(self): self.client.close()

class Index:
    def __init__(self, store, models):
        self.store=store; self.models=models; self.lock=RLock(); self.rows=store.rows(); self.revision=0
    def ingest(self,name,content,size=180,overlap=35):
        name=Path(name).name
        if len(content)>5*1024*1024: raise ValueError('Maximum upload size is 5 MiB')
        digest=hashlib.sha256(content+f':{size}:{overlap}'.encode()).hexdigest()
        doc=str(uuid.uuid5(uuid.NAMESPACE_URL,name+digest))
        with self.lock:
            if any(r['document']==doc for r in self.rows): return {'document':doc,'chunks':0,'duplicate':True}
            rows=[{'id':str(uuid.uuid5(uuid.UUID(doc),f'{page}:{offset}')),'document':doc,'source':name,'page':page,'offset':offset,'text':text} for page,offset,text in chunk_pages(parse(name,content),size,overlap)]
            if not rows: raise ValueError('No extractable text; OCR is not included')
            if len(self.rows)+len(rows)>5000: raise ValueError('Local demo limit: 5000 chunks')
            vectors=self.models.embed([r['text'] for r in rows]); self.store.upsert(rows,vectors)
            self.rows.extend(rows); self.revision+=1
            return {'document':doc,'chunks':len(rows),'duplicate':False}
    def docs(self):
        with self.lock:
            result={}
            for r in self.rows:
                d=result.setdefault(r['document'],{'id':r['document'],'source':r['source'],'chunks':0}); d['chunks']+=1
            return list(result.values())
    def delete(self,doc):
        with self.lock:
            ids=[r['id'] for r in self.rows if r['document']==doc]; self.store.delete(ids)
            self.rows=[r for r in self.rows if r['document']!=doc]; self.revision+=1
            return len(ids)
    def retrieve(self,q,strategy='hybrid',top_k=4,rerank=False,source=None,fault=None,span=None):
        from contextlib import nullcontext
        span=span or (lambda _:nullcontext())
        with self.lock:
            rows=[r for r in self.rows if not source or r['document']==source]; lookup={r['id']:r for r in rows}
            if not rows or fault=='bad_retrieval': return []
            limit=min(len(rows),max(top_k*3,12)); sparse=[]; dense=[]
            if strategy in ('sparse','hybrid'):
                with span('retrieval.bm25'): sparse=bm25(q,rows,limit)
            if strategy in ('dense','hybrid'):
                with span('embedding.query'): vector=self.models.embed([q],query=True)[0]
                with span('qdrant.search'): dense=self.store.search(vector,limit,source)
            with span('retrieval.fusion'):
                ranking=rrf(dense,sparse) if strategy=='hybrid' else dense if strategy=='dense' else sparse
                selected=[dict(lookup[id_],score=score) for id_,score in ranking if id_ in lookup]
            if rerank and selected:
                with span('retrieval.rerank'):
                    selected=[dict(row,rerank_score=score) for row,score in self.models.rerank(q,selected[:12])]
            return selected[:top_k]
