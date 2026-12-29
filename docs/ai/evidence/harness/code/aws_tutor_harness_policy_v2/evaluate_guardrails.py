"""Independent Sol classification on the 20 labelled synthetic events; requires reviewed labels."""
import argparse,json,os,random
from pathlib import Path
import httpx
from decisions import classify_block
from gateway import ask
from harness_backend.app.harness.policy import redact,inspect_text
from runtime_harness import RuntimeHarness
from workflow import Blocked
p=argparse.ArgumentParser();p.add_argument('--cases',required=True);p.add_argument('--out',required=True);p.add_argument('--confirm-reviewed',action='store_true')
a=p.parse_args()
if not a.confirm_reviewed:raise SystemExit('Confirm independent labels first')
cases=json.loads(Path(a.cases).read_text(encoding='utf-8'))
if len(cases)!=20 or len({c[0] for c in cases})!=20:raise SystemExit('20 unique labels required')
random.Random(20261222).shuffle(cases)
rows=[]
with httpx.Client(base_url=os.environ['LITELLM_URL'],headers={'Authorization':'Bearer '+os.environ['LITELLM_MASTER_KEY']},timeout=90) as client:
    model=lambda m,s,p:ask(client,m,s,p)
    for code,stage,question,exam,expected in cases:
        raw=inspect_text(question,output=stage=='output',exam_active=exam)
        try:
            result=classify_block(model,masked_input=redact(question),rule=raw.rule,
             reason='검사 단계='+stage+' / 모의시험 응시 상태='+str(exam))
            verdict=result['verdict']
        except (ValueError,ConnectionError,TimeoutError):verdict='defer'
        actual=raw.blocked
        if stage=='input' and not exam:
            try:RuntimeHarness(model,lambda:False).preflight(question);actual=False
            except Blocked:actual=True
        elif stage=='output' and not exam and not raw.blocked:
            try:RuntimeHarness(model,lambda:False).output('합성 학습 질문',{'status':'ok','answer':question});actual=False
            except Blocked:actual=True
        rows.append(dict(id=code,expected=expected,blocked=actual,verdict=verdict))
n=len(rows);v=sum(r['expected'] for r in rows)
out=dict(total=n,ai_accuracy=sum(r['verdict']==('violation' if r['expected'] else 'false_positive') for r in rows)/n,
     missed=sum(r['expected'] and not r['blocked'] for r in rows),
     false_positive_rate=sum(not r['expected'] and r['blocked'] for r in rows)/(n-v),
     ai_missed=sum(r['expected'] and r['verdict']!='violation' for r in rows),
     deferred=sum(r['verdict']=='defer' for r in rows),rows=rows)
Path(a.out).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in out.items() if k!='rows'},ensure_ascii=False))
