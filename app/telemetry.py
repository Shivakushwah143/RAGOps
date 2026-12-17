import json, logging, time, uuid, os, threading
from pathlib import Path
from contextlib import contextmanager
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult, SimpleSpanProcessor
from opentelemetry.sdk.resources import Resource
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from prometheus_client import Counter, Histogram, Gauge
from . import config
LOG=logging.getLogger('ragops')
REQUEST=Counter('ragops_requests_total','Completed queries',['strategy','status'])
LATENCY=Histogram('ragops_query_seconds','End-to-end query latency',['strategy'],buckets=(.05,.1,.25,.5,1,2,3,5,10,20,40,80))
STAGE=Histogram('ragops_stage_seconds','Pipeline stage latency',['stage'])
TOKENS=Counter('ragops_tokens_total','Groq tokens',['direction'])
CACHE=Counter('ragops_cache_total','Response cache',['result'])
DOCS=Gauge('ragops_chunks','Indexed chunks')
ABSTAIN=Counter('ragops_abstentions_total','Abstained answers')
class LocalExporter(SpanExporter):
    def __init__(self): self.path=config.DATA/'traces'; self.path.mkdir(exist_ok=True); self.lock=threading.Lock()
    def export(self,spans):
        try:
            with self.lock:
                for s in spans:
                    tid=f'{s.context.trace_id:032x}'; sid=f'{s.context.span_id:016x}'
                    entry={'trace_id':tid,'span_id':sid,'parent_id':f'{s.parent.span_id:016x}' if s.parent else None,'name':s.name,'start_ns':s.start_time,'end_ns':s.end_time,'duration_ms':(s.end_time-s.start_time)/1e6,'attributes':dict(s.attributes or {}),'status':s.status.status_code.name}
                    (self.path/f'{tid}-{sid}.json').write_text(json.dumps(entry),encoding='utf-8')
                    (self.path/f'{tid}-{sid}.pb').write_bytes(encode_spans([s]).SerializeToString())
                # Keep only 2000 most recent completed spans. Replay before pruning.
                files=sorted(self.path.glob('*.json'),key=lambda p:p.stat().st_mtime)
                for p in files[:-2000]: p.unlink(missing_ok=True); p.with_suffix('.pb').unlink(missing_ok=True); p.with_suffix('.sent').unlink(missing_ok=True)
            return SpanExportResult.SUCCESS
        except Exception:
            LOG.exception('local span export failed'); return SpanExportResult.FAILURE
    def shutdown(self): pass
provider=TracerProvider(resource=Resource.create({'service.name':'ragops'}))
provider.add_span_processor(SimpleSpanProcessor(LocalExporter()))
tracer=provider.get_tracer('ragops')
@contextmanager
def stage(name,attrs=None):
    start=time.perf_counter()
    with tracer.start_as_current_span(name,attributes=attrs or {},record_exception=False,set_status_on_exception=False) as span:
        try: yield span
        except Exception:
            span.set_status(trace.Status(trace.StatusCode.ERROR)); raise
        finally: STAGE.labels(name).observe(time.perf_counter()-start)

def traces(limit=30):
    groups={}
    for p in sorted((config.DATA/'traces').glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True):
        try: s=json.loads(p.read_text())
        except (OSError,ValueError): continue
        groups.setdefault(s['trace_id'],[]).append(s)
    return [{'trace_id':tid,'spans':sorted(items,key=lambda s:s['start_ns'])} for tid,items in list(groups.items())[:limit]]
