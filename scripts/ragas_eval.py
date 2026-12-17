"""Resumable Ragas semantic evaluation; model traffic goes only to Groq."""
import argparse
import asyncio
import hashlib
import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from .common import REPORT, call, golden


def atomic_save(path, data):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False), encoding='utf-8')
    tmp.replace(path)
    print('Saved', path, flush=True)


async def score(metric, **kwargs):
    for attempt in range(3):
        try:
            value = float((await metric.ascore(**kwargs)).value)
            if not math.isfinite(value) or not 0 <= value <= 1:
                raise ValueError('Invalid judge score')
            return value
        except Exception as exc:
            msg = str(exc).lower()
            limited = any(s in msg for s in ('429', 'rate limit', 'rate_limit'))
            incomplete = ('incompleteoutput' in type(exc).__name__.lower() or
                          'output is incomplete' in msg)
            if attempt == 2 or 'per day' in msg or not (limited or incomplete):
                raise
            delay = 35 * (attempt + 1) if limited else 15
            print(f'Judge {type(exc).__name__}; retry {attempt+1}/2 in {delay}s', flush=True)
            await asyncio.sleep(delay)


async def main():
    p = argparse.ArgumentParser()
    p.add_argument('--limit', type=int, default=3)
    p.add_argument('--min-faithfulness', type=float, default=.7)
    p.add_argument('--max-tokens', type=int, default=3072)
    p.add_argument('--interval', type=float, default=25)
    p.add_argument('--fresh', action='store_true')
    a = p.parse_args()
    if a.limit < 1 or not 0 <= a.min_faithfulness <= 1 or a.max_tokens < 1 or a.interval < 0:
        p.error('Invalid evaluation configuration')
    key = os.getenv('GROQ_API_KEY')
    if not key:
        raise SystemExit('GROQ_API_KEY is required')
    os.environ['RAGAS_DO_NOT_TRACK'] = 'true'
    os.environ['LANGCHAIN_TRACING_V2'] = 'false'
    os.environ['LANGSMITH_TRACING'] = 'false'
    import httpx
    from openai import AsyncOpenAI
    from ragas.llms import llm_factory
    from ragas.metrics.collections import Faithfulness, FactualCorrectness
    model = os.getenv('GROQ_JUDGE_MODEL', 'openai/gpt-oss-120b')
    cases = golden()[:a.limit]
    if not cases:
        raise SystemExit('Empty evaluation dataset')
    config = {'version': 2, 'judge': model, 'max_tokens': a.max_tokens,
              'reasoning_effort': 'low' if model.startswith('openai/gpt-oss-') else None,
              'retrieval': {'strategy': 'hybrid', 'top_k': 3, 'rerank': False},
              'dataset_sha256': hashlib.sha256(json.dumps(cases, sort_keys=True).encode()).hexdigest()}
    checkpoint = REPORT / 'ragas-partial.json'
    rows = []
    if checkpoint.exists():
        previous = json.loads(checkpoint.read_text(encoding='utf-8'))
        if not a.fresh and previous.get('config') == config:
            rows = previous['cases']
            if [r['question'] for r in rows] != [c['question'] for c in cases[:len(rows)]]:
                raise RuntimeError('Checkpoint questions do not match dataset')
            print(f'Resuming: {len(rows)}/{len(cases)} cases already completed', flush=True)
        else:
            stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
            archived = REPORT / f'ragas-partial-{stamp}.json'
            checkpoint.replace(archived)
            print('Preserved previous checkpoint:', archived, flush=True)
    # Throttle every actual HTTP request, including SDK retries and individual metric calls.
    lock = asyncio.Lock()
    last_request = None
    async def pace(request):
        nonlocal last_request
        if request.url.host != 'api.groq.com':
            raise RuntimeError('Unexpected external judge host')
        async with lock:
            if last_request is not None:
                await asyncio.sleep(max(0, a.interval - (time.monotonic() - last_request)))
            last_request = time.monotonic()
            print('Groq judge request', flush=True)

    kwargs = {'max_tokens': a.max_tokens}
    if config['reasoning_effort']:
        kwargs['reasoning_effort'] = config['reasoning_effort']
    async with httpx.AsyncClient(event_hooks={'request': [pace]}, timeout=90) as transport:
        async with AsyncOpenAI(api_key=key, base_url='https://api.groq.com/openai/v1',
                               max_retries=3, timeout=90, http_client=transport) as client:
            judge = llm_factory(model, client=client, provider='openai', **kwargs)
            faith, correct = Faithfulness(llm=judge), FactualCorrectness(llm=judge)
            for i, c in enumerate(cases[len(rows):], start=len(rows)+1):
                print(f'[{i}/{len(cases)}] {c["question"]}', flush=True)
                d = await asyncio.to_thread(call, '/chat', {'question': c['question'], **config['retrieval']})
                if d['mode'] != 'groq':
                    raise RuntimeError('API is not running with Groq configured')
                if d['abstained']:
                    f = fc = 0.0
                else:
                    f = await score(faith, user_input=c['question'], response=d['answer'],
                                    retrieved_contexts=[x['text'] for x in d['citations']])
                    fc = await score(correct, response=d['answer'], reference=c['reference'])
                rows.append({'question': c['question'], 'trace_id': d['trace_id'],
                             'faithfulness': f, 'factual_correctness': fc, 'answer': d['answer']})
                print(f'Faithfulness={f:.3f}, factual correctness={fc:.3f}', flush=True)
                atomic_save(checkpoint, {'config': config, 'complete': False,
                                         'completed_cases': len(rows), 'cases': rows})
    mean = sum(r['faithfulness'] for r in rows)/len(rows)
    passed = mean >= a.min_faithfulness
    report = {'config': config, 'complete': True, 'judge': model, 'faithfulness': mean,
              'factual_correctness': sum(r['factual_correctness'] for r in rows)/len(rows),
              'gate_passed': passed, 'min_faithfulness': a.min_faithfulness, 'cases': rows}
    atomic_save(REPORT/'ragas.json', report)
    atomic_save(checkpoint, {'config': config, 'complete': True, 'completed_cases': len(rows), 'cases': rows})
    return 0 if passed else 2


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
