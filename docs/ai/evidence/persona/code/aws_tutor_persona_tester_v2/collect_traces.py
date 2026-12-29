"""Collect actual metering from admin trace endpoint; no mutation."""
import argparse,getpass,json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from api_client import API,safe_uuid
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--origin',required=True);p.add_argument('--report',nargs='+',required=True)
    p.add_argument('--out',default='trace_costs.json');p.add_argument('--confirm-admin',action='store_true')
    a=p.parse_args()
    if not a.confirm_admin:p.error('Authorized admin only')
    api=API(a.origin);rows=[];seen=set();issues=[]
    try:
        api.login(input('Authorized admin email: '),getpass.getpass('Password: '),role='admin')
        for f in a.report:
            data=json.loads(Path(f).read_text(encoding='utf8'))
            for ev in data.get('events',[]):
                tid=safe_uuid(ev.get('trace_id'))
                if not tid:continue
                h,out,_=api.call('/api/v1/admin/evaluations/trace?trace_id='+tid)
                if h!=200 or out.get('truncated'):
                    issues.append(dict(trace_id=tid,http=h,truncated=bool(out.get('truncated'))))
                if h!=200:continue
                for row in out.get('calls',[]):
                    if row['id'] in seen:continue
                    seen.add(row['id']);rows.append(dict(persona=data['persona'],**row))
    finally:api.logout()
    totals=defaultdict(lambda:dict(calls=0,cost_usd=Decimal(0),estimated=0))
    for r in rows:
        s=totals[(r['persona'],r['alias'])];s['calls']+=1;s['cost_usd']+=Decimal(str(r['cost_usd'] or 0));s['estimated']+=bool(r.get('estimated'))
    report=dict(coverage='Tutor traces exposed by chat only; formal grading/HITL requires DB correlation by answer/approval ID; no zero inference.',
                totals=[dict(persona=k[0],model=k[1],calls=v['calls'],cost_usd=str(v['cost_usd']),estimated=v['estimated']) for k,v in totals.items()],missing_or_truncated=issues)
    Path(a.out).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
