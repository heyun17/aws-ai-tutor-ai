"""Run only after gold labels are reviewed. No student data, no expected labels sent."""
import argparse,json,os
from pathlib import Path
import httpx
from gateway import ask
from grade_quality import evaluate
p=argparse.ArgumentParser()
p.add_argument('--cases',required=True)
p.add_argument('--out',required=True)
p.add_argument('--confirm-reviewed',action='store_true')
a=p.parse_args()
if not a.confirm_reviewed:raise SystemExit('Gold answers and scores must be independently reviewed first')
cases=json.loads(Path(a.cases).read_text(encoding='utf-8'))
if len(cases)!=40:raise SystemExit('Expected 40 gold cases')
with httpx.Client(base_url=os.environ['LITELLM_URL'],headers={'Authorization':'Bearer '+os.environ['LITELLM_MASTER_KEY']},timeout=90) as client:
    result=evaluate(lambda model,system,payload:ask(client,model,system,payload),cases)
Path(a.out).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in result.items() if k!='rows'},ensure_ascii=False))
