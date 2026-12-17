"""Evidently report on deterministic simulated query drift or real local query events."""
import argparse, random, sqlite3, json
from .common import DATA,REPORT,save

def main():
    p=argparse.ArgumentParser();p.add_argument('--real',action='store_true');a=p.parse_args()
    import pandas as pd
    from evidently import Dataset, DataDefinition, Report
    from evidently.presets import DataDriftPreset
    if a.real:
        with sqlite3.connect(DATA/'events.db') as db: rows=[json.loads(x[0]) for x in db.execute('SELECT payload FROM events ORDER BY created')]
        rows=[r for r in rows if r['strategy']=='hybrid' and r['status']!='error' and not r.get('fault')]
        if len(rows)<40:raise SystemExit('Need at least 40 normal hybrid requests; run synthetic mode first.')
        mid=len(rows)//2; ref=pd.DataFrame(rows[:mid]); cur=pd.DataFrame(rows[mid:]); mode='real chronological split'
    else:
        r=random.Random(17)
        def dataset(shift):return pd.DataFrame([{'query_length':r.randint(18,40) if shift else r.randint(3,12),'retrieved':r.randint(1,3) if shift else r.randint(3,5),'intent':r.choices(['deployment','security','observability'],weights=[1,8,1] if shift else [4,2,4])[0]} for _ in range(120)])
        ref,cur=dataset(False),dataset(True);mode='simulated distributions'
    cols=['query_length','retrieved','intent']; definition=DataDefinition(numerical_columns=cols[:2],categorical_columns=cols[2:]); reference=Dataset.from_pandas(ref[cols],data_definition=definition); current=Dataset.from_pandas(cur[cols],data_definition=definition)
    result=Report([DataDriftPreset()]).run(current_data=current,reference_data=reference); result.save_html(str(REPORT/'drift.html')); save('drift-info.json',{'mode':mode,'reference_rows':len(ref),'current_rows':len(cur),'note':'Distribution shift is not proof of declining model accuracy.'}); print('Open',REPORT/'drift.html')
if __name__=='__main__':main()
