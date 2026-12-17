import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
DATA = Path(os.getenv('RAGOPS_DATA', './runtime')).resolve()
DATA.mkdir(parents=True, exist_ok=True)
def flag(name, default=False):
    return os.getenv(name, str(default)).lower() in ('1','true','yes')
MODEL = os.getenv('GROQ_GENERATION_MODEL','openai/gpt-oss-20b')
EMBED = os.getenv('EMBEDDING_MODEL','BAAI/bge-small-en-v1.5')
RERANK = os.getenv('RERANKER_MODEL','Xenova/ms-marco-MiniLM-L-6-v2')
THREADS = max(1,min(4,int(os.getenv('RAGOPS_THREADS','2'))))
