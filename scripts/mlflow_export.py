"""Optional offline MLflow experiment logging. No model calls or server needed."""
import json
from .common import DATA,REPORT
if __name__=='__main__':
    import mlflow
    mlflow.set_tracking_uri((DATA/'mlruns').as_uri());mlflow.set_experiment('ragops-retrieval')
    data=json.loads((REPORT/'benchmark.json').read_text())
    for c in data['configurations']:
        with mlflow.start_run(run_name=c['strategy']+('-rerank' if c['rerank'] else '')):
            mlflow.log_params({'strategy':c['strategy'],'rerank':c['rerank'],'top_k':data['top_k']});mlflow.log_metrics({k:c[k] for k in ('hit_rate','mrr','p95_ms')});mlflow.log_artifact(str(REPORT/'benchmark.json'))
    print('Local experiment runs:',DATA/'mlruns')
