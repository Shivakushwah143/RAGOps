"""Delayed-label evaluation: manually recorded intent labels, not pseudo-labels."""
from .common import call,save
if __name__=='__main__':
    rows=[r for r in call('/events') if r.get('feedback') in ('deployment','security','observability')]; labels=['deployment','security','observability']; result={}
    for l in labels:
        tp=sum(r['intent']==l and r['feedback']==l for r in rows); fp=sum(r['intent']==l and r['feedback']!=l for r in rows); fn=sum(r['intent']!=l and r['feedback']==l for r in rows); result[l]={'support':tp+fn,'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None}
    save('intent.json',{'labeled_examples':len(rows),'per_class':result,'note':'No measured F1 for classes without positive/predicted cases. Use POST /api/feedback/{request_id} to provide a true intent label.'})
