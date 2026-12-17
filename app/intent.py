"""Tiny transparent multinomial Naive Bayes intent classifier, no sklearn runtime."""
from collections import Counter
from math import log
from .retrieval import tokens
TRAIN={'deployment':['deploy container image kubernetes pods','release rollback pipeline deployment','docker compose service restart','scale replica readiness probe'], 'security':['secret credentials rotate token','authentication authorization access permissions','prompt injection security policy','private data redaction'], 'observability':['monitor latency error metrics','trace spans logs debugging','prometheus grafana alerts','drift evaluation faithfulness quality']}
COUNTS={k:Counter(tokens(' '.join(v))) for k,v in TRAIN.items()}; VOCAB=set().union(*COUNTS.values()); TOTAL={k:sum(v.values()) for k,v in COUNTS.items()}
def predict(text):
    q=tokens(text); scores={k:sum(log((c[t]+1)/(TOTAL[k]+len(VOCAB))) for t in q if t in VOCAB) for k,c in COUNTS.items()}
    return max(scores,key=scores.get)
