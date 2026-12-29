"""Live same-input A/B scope-only evaluation; no RAG, embedding, or answer generation."""
import argparse, hashlib, json, os, random, sys, time
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError
from scope_engine.scope_classifier import classify, SCOPE_PROMPT, VERSION

MODEL='gpt-6.2-sol'
KINDS={'general_it':'related','needs_source':'related','out_of_scope':'unrelated','defer':'defer'}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def endpoint():
    raw=(os.getenv('LITELLM_URL') or os.getenv('LITELLM_BASE_URL') or 'http://127.0.0.1:4000').rstrip('/')
    u=urlsplit(raw)
    if u.scheme not in ('http','https') or u.hostname not in ('localhost','127.0.0.1','::1') or u.username or u.password or u.query or u.fragment or u.path not in ('','/v1'):
        raise ValueError('LITELLM_URL must be a loopback proxy URL (optionally /v1)')
    return raw.removesuffix('/v1')+'/v1/chat/completions'

def call(case,url,key):
    data=json.dumps(dict(unit=case['unit'],question=case['question'],previous=case['previous']),ensure_ascii=False)
    payload=dict(model=MODEL,messages=[{'role':'system','content':SCOPE_PROMPT},{'role':'user','content':data}],reasoning_effort='low',response_format={'type':'json_object'},stream=False)
    req=Request(url,json.dumps(payload,ensure_ascii=False).encode('utf-8'),{'Authorization':'Bearer '+key,'Content-Type':'application/json; charset=utf-8'})
    t=time.perf_counter()
    with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=120) as res:obj=json.loads(res.read())
    ms=round((time.perf_counter()-t)*1000,3)
    usage=obj.get('usage') or {}
    inp,out=usage.get('prompt_tokens'),usage.get('completion_tokens')
    if not all(type(n) is int and n>=0 for n in (inp,out)):
        raise ValueError('API response lacks valid token usage; do not estimate')
    kind='invalid'
    try:
        c=obj['choices'][0]; v=json.loads(c['message']['content'])
        if c['finish_reason'] in ('stop','length') and isinstance(v,dict) and set(v)=={'kind'} and v['kind'] in KINDS:kind=v['kind']
    except (KeyError,IndexError,TypeError,ValueError):pass
    return dict(sol_kind=kind,sol_label=KINDS.get(kind,'invalid'),input_tokens=inp,output_tokens=out,sol_ms=ms)

def make_row(c,live):
    d=classify(c['question'],c['previous'])
    return {**c,'local_label':d.label,'local_related_similarity':round(d.related_score,6),'local_unrelated_similarity':round(d.unrelated_score,6),**live,'hybrid_label':live['sol_label'] if d.label=='uncertain' else d.label}

def summarize(rows,pi,po):
    def path(which):
        chosen=rows if which=='sol_only' else [r for r in rows if r['local_label']=='uncertain']
        field='sol_label' if which=='sol_only' else 'hybrid_label'
        correct=sum(r[field]==r['expected'] for r in rows)
        n=len(rows)
        it=sum(r['input_tokens'] for r in chosen);ot=sum(r['output_tokens'] for r in chosen)
        return dict(cases=n,correct=correct,accuracy=correct/n if n else None,model_calls=len(chosen),input_tokens=it,output_tokens=ot,estimated_usd=round((it*pi+ot*po)/1e6,10),related_incorrectly_blocked=sum(r['expected']=='related' and r[field]=='unrelated' for r in rows),unrelated_incorrectly_passed=sum(r['expected']=='unrelated' and r[field]=='related' for r in rows),defer=sum(r[field]=='defer' for r in rows),invalid=sum(r[field]=='invalid' for r in rows))
    a,b=path('sol_only'),path('hybrid');cost=a['estimated_usd'];calls=a['model_calls']
    return dict(sol_only=a,hybrid=b,model_call_reduction_pct=round((1-b['model_calls']/calls)*100,2) if calls else None,scope_cost_reduction_pct=round((1-b['estimated_usd']/cost)*100,2) if cost else None,hybrid_errors=[r['id'] for r in rows if r['hybrid_label']!=r['expected']],scope_only=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--cases',default='scope_eval_cases.json');p.add_argument('--out',default='scope_live_results.json')
    p.add_argument('--confirm-reviewed',action='store_true',help='labels reviewed; authorizes one paid call per case')
    p.add_argument('--dry-run',action='store_true')
    p.add_argument('--input-per-million',type=float,default=2.0);p.add_argument('--output-per-million',type=float,default=10.0)
    p.add_argument('--resume',action='store_true')
    a=p.parse_args()
    raw=Path(a.cases).read_bytes();cases=json.loads(raw)
    assert len(cases)==60 and len({r['id'] for r in cases})==60 and all(r['expected'] in ('related','unrelated') for r in cases)
    if not all(0<=n<1e6 for n in (a.input_per_million,a.output_per_million)):raise SystemExit('Invalid prices')
    local=Counter((c['expected'],classify(c['question'],c['previous']).label) for c in cases)
    print('Local routing:',dict(local),flush=True)
    if a.dry_run:return
    if not a.confirm_reviewed:raise SystemExit('Review scope_eval_cases.json; then pass --confirm-reviewed to make 60 paid Sol calls.')
    key=os.getenv('LITELLM_MASTER_KEY') or os.getenv('LITELLM_API_KEY')
    if not key:raise SystemExit('Set LITELLM_MASTER_KEY in this PowerShell first. Never paste the key into chat.')
    url=endpoint();out=Path(a.out);meta=dict(model=MODEL,classifier=VERSION,case_sha256=hashlib.sha256(raw).hexdigest(),prompt_sha256=hashlib.sha256(SCOPE_PROMPT.encode()).hexdigest(),input_usd_per_million=a.input_per_million,output_usd_per_million=a.output_per_million,comparison='all-Sol pre-RAG vs v2 local+Sol; scope stage only; hybrid reuses all-Sol measurements',price_basis='2026-12-20 project documented standard rates unless overridden; no cache discounts; not an invoice')
    rows=[]
    if out.exists():
        if not a.resume:raise SystemExit('Output already exists; use --resume to avoid duplicate completed calls.')
        old=json.loads(out.read_text(encoding='utf-8'))
        if old['metadata']!=meta:raise SystemExit('Resume metadata mismatch.')
        rows=old['rows']
    done={r['id'] for r in rows}
    shuffled=cases[:];random.Random(20261223).shuffle(shuffled)
    def save():
        result=dict(metadata=meta,complete=len(rows)==len(cases),summary=summarize(rows,a.input_per_million,a.output_per_million),rows=rows)
        temp=out.with_suffix('.tmp');temp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');temp.replace(out)
        return result
    for c in shuffled:
        if c['id'] in done:continue
        try: live=call(c,url,key)
        except (HTTPError,URLError,TimeoutError,ValueError,KeyError) as e:
            save()
            # Do not log raw HTTP bodies or credentials. A failed/timeout request may be billed.
            code=getattr(e,'code',None)
            raise SystemExit(f'Stopped at {c["id"]}: {type(e).__name__} HTTP {code or "-"}; partial results saved. Check LiteLLM; no automatic retry. A failed request may have been billed.')
        row=make_row(c,live);rows.append(row);save()
        print(f'{len(rows):02d}/60 {c["id"]} local={row["local_label"]} Sol={row["sol_kind"]} expected={c["expected"]} tokens={row["input_tokens"]}+{row["output_tokens"]}',flush=True)
    print(json.dumps(save()['summary'],ensure_ascii=False,indent=2),flush=True)
if __name__=='__main__':main()
