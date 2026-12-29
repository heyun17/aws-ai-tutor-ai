"""Student checks only appeal IDs from their own synthetic run; may trigger approved replay."""
import argparse,getpass,json
from pathlib import Path
from api_client import API,safe_uuid
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--origin',required=True);p.add_argument('--report',required=True);p.add_argument('--confirm-test-account',action='store_true')
    a=p.parse_args()
    if not a.confirm_test_account:p.error('Dedicated student only; approved replay may call AI')
    data=json.loads(Path(a.report).read_text(encoding='utf8'));api=API(a.origin)
    try:
        api.login(input('Same dedicated student email: '),getpass.getpass('Password: '))
        for row in data.get('appeals',[]):
            aid=safe_uuid(row.get('id'))
            if not aid:continue
            h,v,_=api.call('/api/v1/appeals/'+aid)
            print(aid,h,json.dumps({k:v.get(k) for k in ('kind','status','decision','initial_score','final_score','replay_status')},ensure_ascii=False))
    finally:api.logout()
if __name__=='__main__':main()
