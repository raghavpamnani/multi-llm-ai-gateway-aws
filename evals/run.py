"""Run fixture contract evaluations or opt-in live gateway evaluations."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4
from urllib.parse import urlparse
from .scoring import score
ROOT = Path(__file__).resolve().parent


def load_cases():
    return [json.loads(line) for line in (ROOT/'datasets/cases.jsonl').read_text().splitlines() if line.strip()]


def offline_client():
    from unittest.mock import patch
    from types import SimpleNamespace
    with patch.dict(os.environ,{'AUTH_ENABLED':'false','RAG_ENABLED':'false','OPENAI_MODELS':'','BEDROCK_MODELS':'','MODEL_PRICING_JSON':'{}','TELEMETRY_ENABLED':'false','WEB_DIST':''}):
        from fastapi.testclient import TestClient
        from gateway.main import create_app, ModelInfo, ChatResponse, Message, Usage
        class Provider:
            def __init__(self): self.outputs = []
            def models(self): return [ModelInfo(id='fixture/eval',provider='fixture',description='Scripted evaluation double; no real inference')]
            def chat(self,request):
                if not self.outputs: raise RuntimeError('Unexpected fixture model call')
                item = self.outputs.pop(0)
                return ChatResponse(request_id=str(uuid4()),model=request.model,provider='fixture',message=Message(role='assistant',content=json.dumps(item) if isinstance(item,dict) else item),finish_reason='stop',usage=Usage(input_tokens=0,output_tokens=0,total_tokens=0,measurement='provider_tokens'),estimated_cost_usd=None)
        class Store:
            def __init__(self): self.documents = []
            def upload(self,document):
                self.documents.append(document)
                return {'name':document.name,'chunks':1,'document_id':str(len(self.documents))}
            def retrieve(self,query):
                words = set(query.lower().split())
                ranked = sorted(enumerate(self.documents),key=lambda entry:len(words.intersection(entry[1].text.lower().split())),reverse=True)
                matches = [(i,doc) for i,doc in ranked if words.intersection(doc.text.lower().split())]
                return [{'id':str(n+1),'document_id':str(i+1),'name':doc.name,'chunk':1,'excerpt':doc.text} for n,(i,doc) in enumerate(matches[:4])]
        provider = Provider()
        client = TestClient(create_app(provider,Store(),auth=SimpleNamespace(enabled=False)))
    return client,provider


def evaluate(client,cases,model,provider=None,visibility_wait=0):
    if provider is None:
        config = client.get('/auth/config'); config.raise_for_status()
        if config.json().get('enabled') is not True: raise ValueError('Live evaluation requires authenticated gateway')
        discovery = client.get('/v1/models'); discovery.raise_for_status()
        if not any(item['id'] == model and item['provider'] != 'mock' for item in discovery.json()): raise ValueError('Model is not enabled')
        status = client.get('/v1/rag/status'); status.raise_for_status()
        if status.json().get('enabled') is not True: raise ValueError('RAG is not enabled')
    fixtures = json.loads((ROOT/'fixtures/responses.json').read_text())
    prefix = 'eval-'+uuid4().hex[:10]+'-'
    names = {}
    for document in json.loads((ROOT/'datasets/documents.json').read_text()):
        name = prefix+document['name']
        response = client.post('/v1/rag/documents',json={**document,'name':name})
        response.raise_for_status()
        names[document['name']] = name
    if visibility_wait:
        from time import sleep
        sleep(visibility_wait)
    rows = []
    for case in cases:
        if provider is not None: provider.outputs = list(fixtures[case['id']])
        category = case['category']
        endpoint = {'quality':'/v1/chat','rag':'/v1/rag/query','agent':'/v1/agent/run'}[category]
        payload = {'model':model,'messages':[{'role':'user','content':case['question']}],'max_output_tokens':512} if category == 'quality' else {'model':model,'question':case['question']}
        start = perf_counter()
        try:
            response = client.post(endpoint,json=payload)
            response.raise_for_status()
            result = response.json()
            row = score(case,result,names)
            # Do not store raw prompts/responses/documents/tokens in the report.
            row['http_status'] = response.status_code
            generation = result if category == 'quality' else result.get('generation') or {}
            row['usage'] = generation.get('usage')
            route = generation.get('routing') or {}
            row['known_estimated_cost_usd'] = result.get('known_estimated_cost_usd') if category == 'agent' else route.get('known_estimated_cost_usd',generation.get('estimated_cost_usd'))
            row['cost_complete'] = result.get('cost_complete',False) if category == 'agent' else route.get('cost_complete',False)
        except Exception:
            row = {'id':case['id'],'category':category,'checks':{'request_succeeded':False},'score':0,'passed':False,'error':'request_failed_or_invalid_result'}
        row['latency_ms'] = round((perf_counter()-start)*1000)
        rows.append(row)
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=['offline','live'],default='offline')
    parser.add_argument('--allow-paid',action='store_true')
    parser.add_argument('--base-url')
    parser.add_argument('--model')
    parser.add_argument('--index-wait-seconds',type=int,default=30)
    parser.add_argument('--report',default='evals/reports/latest.json')
    args = parser.parse_args(argv)
    if not 0 <= args.index_wait_seconds <= 60: parser.error('Index wait must be between 0 and 60 seconds')
    cases = load_cases()
    if args.mode == 'live':
        if not args.allow_paid or not args.base_url or not args.model or not os.getenv('EVAL_ACCESS_TOKEN'):
            parser.error('Live runs require --allow-paid, --base-url, --model, and EVAL_ACCESS_TOKEN (Cognito admins access token)')
        url = urlparse(args.base_url)
        if url.username or url.password or url.query or url.fragment or url.path not in {'','/'} or not (url.scheme == 'https' or url.scheme == 'http' and url.hostname in {'localhost','127.0.0.1'}):
            parser.error('Use an HTTPS origin, or localhost HTTP, without credentials, path or query')
        if args.model in {'auto','mock-echo'}: parser.error('Choose an explicit live model ID for comparable results')
        import httpx
        client = httpx.Client(base_url=args.base_url,headers={'Authorization':'Bearer '+os.environ['EVAL_ACCESS_TOKEN']},timeout=180,follow_redirects=False)
        provider = None
    else:
        client,provider = offline_client()
    from unittest.mock import patch
    from contextlib import nullcontext
    no_external_tracing = patch.dict(os.environ,{'LANGSMITH_TRACING':'false','LANGCHAIN_TRACING_V2':'false'}) if provider is not None else nullcontext()
    with client, no_external_tracing:
        try:
            rows = evaluate(client,cases,args.model if args.mode == 'live' else 'fixture/eval',provider,args.index_wait_seconds if args.mode == 'live' else 0)
        except Exception:
            print('Evaluation setup failed. Check admin access, dedicated RAG index, and document storage; no raw server details were logged.')
            return 2
    summary = {category:{'passed':sum(row['passed'] for row in rows if row['category']==category),'total':sum(row['category']==category for row in rows)} for category in ['quality','rag','agent']}
    report = {'mode':args.mode,'scope':'scripted integration contracts; not real-model quality' if provider else 'live heuristic evaluation; human review still required',
        'timestamp':datetime.now(timezone.utc).isoformat(),'model':args.model if args.mode == 'live' else 'fixture/eval',
        'dataset_sha256':hashlib.sha256((ROOT/'datasets/cases.jsonl').read_bytes()+(ROOT/'datasets/documents.json').read_bytes()).hexdigest(),
        'grader_sha256':hashlib.sha256((ROOT/'scoring.py').read_bytes()).hexdigest(),
        'fixture_sha256':hashlib.sha256((ROOT/'fixtures/responses.json').read_bytes()).hexdigest() if provider else None,
        'passed':all(row['passed'] for row in rows),'summary':summary,'results':rows}
    output = Path(args.report); output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'mode':report['mode'],'passed':report['passed'],'summary':summary,'report':str(output)}))
    return 0 if report['passed'] else 1

if __name__ == '__main__': raise SystemExit(main())
