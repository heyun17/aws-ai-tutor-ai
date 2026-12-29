from tutor import *
item=dict(code='MX-Q01',kind='mcq',answer_key='B',explanation='학습자마다 고유한 경로를 사용합니다.')
def ask(model,system,text):
    assert 'answer_key' not in text
    q=json.loads(text)['question']
    if q=='fail' or (model==LUNA and q=='skip'):return {'supported':False}
    return dict(supported=True,choice='A' if model==LUNA and q=='wrong' else 'B',
        answer='고유 경로를 사용합니다.',citations=[dict(code='REF-'+item['code'],quote='존재하지 않는 인용문입니다' if model==LUNA and q=='quote' else item['explanation'])])
g=build(lambda q:[],ask)
def run(q,expected,status='ok'):
    out=g.invoke(dict(item=item.copy(),question=q,quiz=False,followup=False,complex_query=False),
        {'configurable':{'thread_id':'test'}})['result']
    assert [a['model'] for a in out['attempts']]==expected and out['status']==status,out
    print(q,out['attempts'])
run('basic',[LUNA])
run('wrong',[LUNA,SOL])
run('quote',[LUNA,SOL])
run('skip',[LUNA,SOL])
run('fail',[LUNA,SOL],'insufficient')
run('만약 조건이 달라지면?',[SOL])
item['code']='MX-Q06'
run('direct',[SOL])
assert sum(first_model({'code':f'MX-Q{i:02}'},'')==LUNA for i in range(1,31))==23
print('PASS: offline routing')
