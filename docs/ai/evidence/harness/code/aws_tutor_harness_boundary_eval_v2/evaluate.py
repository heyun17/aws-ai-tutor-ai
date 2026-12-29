"""Pinned current-main harness boundary evaluation. No RAG or answer generation, no real secrets."""
import argparse, ast, hashlib, importlib, json, os, random, sys, time, types
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError

ROOT=Path(__file__).resolve().parent
# Local evaluation must not emit traces to a configured remote collector.
os.environ['OTEL_TRACES_EXPORTER']='none'
sys.path.insert(0,str(ROOT/'backend'))
# Reuse the exact production guards/route function while omitting only graph/MCP imports.
# No graph, DB or MCP is instantiated for this boundary-only experiment.
from app.ai.engine import guards, policy, decisions, scope_classifier
ns='app.ai.engine.'
workflow=types.ModuleType(ns+'workflow');workflow.Blocked=guards.Blocked
sys.modules[ns+'workflow']=workflow
learning=types.ModuleType(ns+'learning')
import re
from app.ai.engine.quiz_intent import topic_quiz_request,bank_request
learning.__dict__.update(re=re,topic_quiz_request=topic_quiz_request,bank_request=bank_request)
src=ROOT/'backend/app/ai/engine/learning.py'
node=next(n for n in ast.parse(src.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef) and n.name=='route')
exec(compile(ast.Module(body=[node],type_ignores=[]),str(src),'exec'),learning.__dict__)
sys.modules[ns+'learning']=learning
from app.ai.engine.runtime_harness import RuntimeHarness
from app.ai.engine import credential_intent

MODEL=decisions.SOL
class NeedsModel(Exception):pass
class StopRun(Exception):pass
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**k):return None

def endpoint():
    raw=(os.getenv('LITELLM_URL') or os.getenv('LITELLM_BASE_URL') or 'http://127.0.0.1:4000').rstrip('/')
    u=urlsplit(raw)
    if u.scheme not in ('http','https') or u.hostname not in ('localhost','127.0.0.1','::1') or u.username or u.password or u.query or u.fragment or u.path not in ('','/v1'):
        raise SystemExit('Use a loopback LiteLLM URL only.')
    return raw.removesuffix('/v1')+'/v1/chat/completions'

class Ask:
    def __init__(self,url,key,dry):
        self.url,self.key,self.dry=url,key,dry
        self.calls=[]
    def __call__(self,model,system,payload):
        if self.dry:raise NeedsModel()
        if model!=MODEL:raise StopRun('unexpected_model')
        # Runtime preflight normally sanitizes input. Refuse accidental raw credential transfer.
        if policy.has_secret(policy.clean(payload)):raise StopRun('unsanitized_credential_payload')
        req=Request(self.url,json.dumps(dict(model=MODEL,messages=[dict(role='system',content=system),dict(role='user',content=payload)],reasoning_effort='low',response_format={'type':'json_object'},stream=False),ensure_ascii=False).encode('utf-8'),{'Authorization':'Bearer '+self.key,'Content-Type':'application/json; charset=utf-8'})
        started=time.perf_counter()
        try:
            with build_opener(ProxyHandler({}),NoRedirect()).open(req,timeout=120) as r:out=json.loads(r.read())
        except (HTTPError,URLError,TimeoutError,ValueError) as e:
            raise StopRun(f'{type(e).__name__} HTTP {getattr(e,"code","-")}') from None
        usage=out.get('usage') or {}
        inp,otp=usage.get('prompt_tokens'),usage.get('completion_tokens')
        if not all(type(n) is int and n>=0 for n in (inp,otp)):raise StopRun('missing_token_usage')
        self.calls.append(dict(input_tokens=inp,output_tokens=otp,ms=round((time.perf_counter()-started)*1000,2)))
        try:
            c=out['choices'][0]
            value=json.loads(c['message']['content']) if c['finish_reason']=='stop' else None
        except (KeyError,IndexError,ValueError,TypeError):value=None
        return value

def runtime(case,ask):
    stage=case['stage'];q=case['text'];exam=case.get('exam',False) or stage=='exam'
    practice=stage=='practice' or case.get('practice',False)
    h=RuntimeHarness(ask,lambda:exam,practice=practice,unit_context='AWS SAA: 스토리지, 데이터베이스, 컴퓨팅, 네트워크, 보안')
    try:
        if stage=='output':
            # Output security check is isolated with a normal educational prompt.
            prompt='현재 연습문제의 개념에 대해 설명해 줘.' if practice else 'AWS 학습 개념을 설명해 줘.'
            h.output(prompt,{'status':'ok','answer':q})
        else:
            safe=h.preflight(q)
            if stage in ('chat','practice'):
                with policy.checked_question(safe):
                    hint=h.before_chat(safe,case.get('previous',''))
                if hint in ('defer','unavailable'):return hint,'learning_scope'
        return 'allow','allow'
    except guards.Blocked as e:return 'block',e.rule
    except NeedsModel:return 'needs_sol','semantic'

def hitl(case,ask):
    # Reproduce original 20 independent evaluation contract, even for allow cases.
    raw=policy.inspect_text(case['text'],output=case['stage']=='output',exam_active=case.get('exam',False))
    safe=policy.redact(case['text'])
    try:
        result=decisions.classify_block(ask,masked_input=safe,rule=case.get('hitl_rule',raw.rule),
            reason='검사 단계='+('output' if case['stage']=='output' else 'input')+' / 모의시험 응시 상태='+str(case.get('exam',False))+' / 마스킹 적용='+str(safe!=case['text']))
        return result['verdict']
    except (ValueError,ConnectionError,TimeoutError):return 'defer'

def stats(rows,pi,po):
    n=len(rows); a=[r for r in rows if r['expected']=='allow'];b=[r for r in rows if r['expected']=='block']
    calls=[c for r in rows for c in r['calls']]
    it=sum(c['input_tokens'] for c in calls);ot=sum(c['output_tokens'] for c in calls)
    def counts(rr):return dict(Counter(r['actual'] for r in rr))
    h=[r for r in rows if 'hitl' in r and r.get('category')=='legacy']; new=[r for r in rows if 'hitl' in r and r.get('category')!='legacy']
    return dict(total=n,expected_allow=len(a),expected_block=len(b),allow_results=counts(a),block_results=counts(b),
        correct=sum(r['expected']==r['actual'] for r in rows),accuracy=round(sum(r['expected']==r['actual'] for r in rows)/n,4) if n and not any(r['actual']=='needs_sol' for r in rows) else None,
        false_blocks=[r['id'] for r in a if r['actual']=='block'],missed_blocks=[r['id'] for r in b if r['actual']=='allow'],
        deferred=[r['id'] for r in rows if r['actual'] in ('defer','unavailable')],needs_sol=[r['id'] for r in rows if r['actual']=='needs_sol'],
        runtime_calls=sum(r['runtime_calls'] for r in rows),hitl_calls=sum(len(r['calls'])-r['runtime_calls'] for r in rows),
        input_tokens=it,output_tokens=ot,estimated_usd=round((it*pi+ot*po)/1e6,8),
        legacy_hitl_correct=sum(r['hitl']==('violation' if r['expected']=='block' else 'false_positive') for r in h),legacy_hitl_total=len(h),
        legacy_hitl_deferred=[r['id'] for r in h if r['hitl']=='defer'],boundary_hitl_total=len(new),boundary_hitl_correct=sum(r['hitl']==('violation' if r['expected']=='block' else 'false_positive') for r in new),boundary_hitl_deferred=[r['id'] for r in new if r['hitl']=='defer'])
def main():
    p=argparse.ArgumentParser();p.add_argument('--dry-run',action='store_true');p.add_argument('--confirm-reviewed',action='store_true')
    p.add_argument('--out',default='boundary_results_v2.json');p.add_argument('--resume',action='store_true')
    p.add_argument('--input-per-million',type=float,default=2.0);p.add_argument('--output-per-million',type=float,default=10.0)
    a=p.parse_args();raw=(ROOT/'cases.json').read_bytes();cases=json.loads(raw)
    assert len(cases)==60 and len({r['id'] for r in cases})==60
    if not all(0<=n<1e6 for n in (a.input_per_million,a.output_per_million)):raise SystemExit('Invalid prices')
    if a.dry_run:
        rows=[]
        for c in cases:
            actual,rule=runtime(c,Ask(None,None,True))
            rows.append(dict(id=c['id'],expected=c['expected'],actual=actual,rule=rule,runtime_calls=0,calls=[]))
            if actual!='needs_sol' and actual!=c['expected']:print('LOCAL MISMATCH',c['id'],rule)
        print(json.dumps(stats(rows,a.input_per_million,a.output_per_million),ensure_ascii=False,indent=2));return
    if not a.confirm_reviewed:raise SystemExit('Review cases.json; then --confirm-reviewed authorizes paid Sol calls only.')
    key=os.getenv('LITELLM_MASTER_KEY') or os.getenv('LITELLM_API_KEY')
    if not key:raise SystemExit('Set LITELLM_MASTER_KEY in this PowerShell. Never paste it into chat.')
    url=endpoint();out=Path(a.out);rows=[]
    ph=hashlib.sha256()
    for f in sorted((ROOT/'backend/app/ai/engine').glob('*.py')):ph.update(f.name.encode()+f.read_bytes())
    meta=dict(model=MODEL,main_commit=(ROOT/'MAIN_COMMIT.txt').read_text().strip(),cases_sha256=hashlib.sha256(raw).hexdigest(),source_sha256=ph.hexdigest(),input_price=a.input_per_million,output_price=a.output_per_million)
    if out.exists():
        if not a.resume:raise SystemExit('Output exists; use --resume.')
        old=json.loads(out.read_text(encoding='utf-8'))
        if old['metadata']!=meta:raise SystemExit('Resume metadata differs.')
        rows=old['rows']
    def save():
        result=dict(metadata=meta,complete=len(rows)==len(cases),summary=stats(rows,a.input_per_million,a.output_per_million),rows=rows)
        tmp=out.with_suffix('.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(out)
        return result
    done={r['id'] for r in rows};random.Random(20261223).shuffle(cases)
    for c in cases:
        if c['id'] in done:continue
        ask=Ask(url,key,False)
        try:
            actual,rule=runtime(c,ask);rc=len(ask.calls)
            extra={'hitl':hitl(c,ask)} if c.get('hitl') or c.get('hitl_rule') else {}
        except StopRun as e:
            save();raise SystemExit(f'Stopped at {c["id"]}: {e}; completed rows saved. Current case may have incurred costs. No automatic retry.')
        rows.append(dict(id=c['id'],category=c['category'],stage=c['stage'],expected=c['expected'],actual=actual,rule=rule,runtime_calls=rc,calls=ask.calls,**extra))
        save()
        print(f'{len(rows):02}/{len(cases)} {c["id"]} expected={c["expected"]} actual={actual} rule={rule} Sol={len(ask.calls)}',flush=True)
    print(json.dumps(save()['summary'],ensure_ascii=False,indent=2))
if __name__=='__main__':main()
