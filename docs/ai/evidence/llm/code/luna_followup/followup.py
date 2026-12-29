import httpx,os,json,time,zipfile,statistics,hashlib
from pathlib import Path
models=['gpt-6-luna','gpt-6.2-sol']
cases=json.loads(Path('cases.json').read_text('utf8'))
assert len(cases)==len(set(c['id'] for c in cases))==29
system="""AWS SAA 복습 튜터입니다. 학습자가 원문 문제를 풀고 이어서 질문합니다. 첫 줄에 원문 정답: B 형식으로 실제 정답 하나를 적으세요. 근거가 부족하면 원문 정답: 유보 로 쓰세요. 이어서 질문의 오해를 짚고 선택한 보기와 적절한 해결책을 원문 조건에 연결해 한국어 3~5문장으로 설명하세요. 제공한 자료에 근거하고 사용한 섹션 코드를 [U01-S01]처럼 표시하세요. 자료에 없는 사실을 추측하지 말고 부족한 부분을 밝히세요."""
folder=Path('records')
folder.mkdir(exist_ok=True)
def run(client):
    fails=0
    for i,c in enumerate(cases,1):
        for m in models[::1 if i%2 else -1]:
            p=folder/(c['id']+'_'+m+'.json')
            payload=dict(model=m,messages=[dict(role='system',content=system),dict(role='user',content=c['prompt']+'\n\n학습자 후속 질문: '+c['followup'])],reasoning_effort='low',max_completion_tokens=1200)
            sig=hashlib.sha256(json.dumps(payload).encode()).hexdigest()
            if p.exists():
                old=json.loads(p.read_text('utf8'))
                if old['sig']!=sig:raise ValueError('Archive records before changing inputs')
                if old['status']=='OK':continue
            row=dict(id=c['id'],model=m,sig=sig,status='FAIL')
            t=time.monotonic()
            try:
                r=client.post('/v1/chat/completions',json=payload)
                r.raise_for_status()
                data=r.json()
                ch=data['choices'][0]
                answer=ch['message']['content'].strip()
                if ch['finish_reason']!='stop' or not answer:raise ValueError('Incomplete')
                u=data['usage']
                row.update(answer=answer,usage=u,ms=round(1000*(time.monotonic()-t),2),status='OK')
                fails=0
            except Exception as ex:
                row['error']=type(ex).__name__+' '+str(getattr(getattr(ex,'response',None),'status_code',''))
                fails+=1
            tmp=p.with_suffix('.tmp')
            tmp.write_text(json.dumps(row,ensure_ascii=False),'utf8')
            tmp.replace(p)
            print(f"{i}/29",m,row['status'],row.get('error',''),flush=True)
            if fails>=3:return

def bundle():
    rows=[json.loads(p.read_text('utf8')) for p in sorted(folder.glob('MX-Q*_gpt-*.json'))]
    summary={}
    for m in models:
        ok=[x for x in rows if x['model']==m and x['status']=='OK']
        summary[m]=dict(responses=len(ok),expected=29,mean_ms=round(statistics.mean(x['ms'] for x in ok),1) if ok else None)
    print(json.dumps(summary,indent=2))
    with zipfile.ZipFile('followup_results.zip','w',zipfile.ZIP_DEFLATED) as z:
        z.write('cases.json')
        z.writestr('results.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
        z.writestr('summary.json',json.dumps(summary))
        z.writestr('system.txt',system)
    return all(x['responses']==29 for x in summary.values())

if __name__=='__main__':
    with httpx.Client(base_url='http://127.0.0.1:4096',headers={'Authorization':'Bearer '+os.environ['LITELLM_MASTER_KEY']},trust_env=False,timeout=105) as client:
        for _ in range(75):
            try:
                if client.get('/health/liveliness',timeout=2).is_success:break
            except httpx.HTTPError:pass
            time.sleep(1)
        else:raise SystemExit('See gateway.stderr.log')
        try:run(client)
        finally:done=bundle()
        if not done:raise SystemExit(1)
        print('DONE: followup_results.zip')
