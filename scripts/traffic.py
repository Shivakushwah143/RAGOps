import argparse
from .common import call,golden
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--count',type=int,default=10);p.add_argument('--fault',choices=['slow','bad_retrieval','provider_error']);a=p.parse_args(); cases=golden()
    for i in range(a.count):
        try: d=call('/chat',{'question':cases[i%len(cases)]['question'],'strategy':'hybrid','fault':a.fault}); print(i,d['latency_ms'],d['abstained'],d['cache_hit'])
        except Exception as e:print(i,type(e).__name__,str(e)[:200])
