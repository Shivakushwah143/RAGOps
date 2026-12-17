"""Compare source-level hit rate / MRR / latency; no external AI calls."""
import argparse, statistics, sys
from .common import call,golden,save

def main():
    p=argparse.ArgumentParser();p.add_argument('--fault',choices=['bad_retrieval']);p.add_argument('--min-hit',type=float,default=.75);p.add_argument('--top-k',type=int,default=2,choices=range(1,9));p.add_argument('--no-rerank',action='store_true');a=p.parse_args()
    configurations=[('sparse',False),('dense',False),('hybrid',False)]+([] if a.no_rerank else [('hybrid',True)])
    report=[]
    for strategy,rerank in configurations:
        cases=[]
        for case in golden():
            d=call('/retrieve',{'question':case['question'],'strategy':strategy,'rerank':rerank,'top_k':a.top_k,'fault':a.fault}); sources=[r['source'] for r in d['results']]; rank=next((i+1 for i,s in enumerate(sources) if s==case['source']),0)
            cases.append({'question':case['question'],'expected_source':case['source'],'sources':sources,'hit':int(bool(rank)),'reciprocal_rank':1/rank if rank else 0,'latency_ms':d['latency_ms']})
        lat=sorted(c['latency_ms'] for c in cases); row={'strategy':strategy,'rerank':rerank,'hit_rate':statistics.mean(c['hit'] for c in cases),'mrr':statistics.mean(c['reciprocal_rank'] for c in cases),'p95_ms':lat[__import__('math').ceil(.95*len(lat))-1],'cases':cases}; report.append(row); print({k:v for k,v in row.items() if k!='cases'})
    # Gate the predeclared hybrid configuration, not whichever happened to score best.
    candidate=next(r for r in report if r['strategy']=='hybrid' and not r['rerank']); passed=candidate['hit_rate']>=a.min_hit
    save('benchmark-fault.json' if a.fault else 'benchmark.json',{'top_k':a.top_k,'threshold':a.min_hit,'gate_passed':passed,'configurations':report}); return 0 if passed else 2
if __name__=='__main__':sys.exit(main())
