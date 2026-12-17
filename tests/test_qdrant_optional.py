"""Actual Qdrant persistence and search, no model download. Runs when client installed."""
import pytest
from app import config
from app.retrieval import QdrantStore
import uuid

def test_real_qdrant_persistence(tmp_path,monkeypatch):
    pytest.importorskip('qdrant_client')
    monkeypatch.setattr(config,'DATA',tmp_path);monkeypatch.setenv('QDRANT_URL','')
    id_=str(uuid.uuid4());doc=str(uuid.uuid4());row={'id':id_,'document':doc,'source':'test.txt','page':1,'offset':0,'text':'hello world'};vec=[1.0]+[0.0]*383
    store=QdrantStore()
    try:store.upsert([row],[vec]);assert store.search(vec,1,doc)[0][0]==id_
    finally:store.close()
    store=QdrantStore()
    try:assert store.rows()[0]['id']==id_;store.delete([id_]);assert not store.rows()
    finally:store.close()
