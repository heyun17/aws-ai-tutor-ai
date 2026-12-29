import json
from tutor import build
from official_index import excerpt
def case(target,expected,status='ok'):
    trace=[]
    def rows(code):
        trace.append(code)
        return [dict(section_code=code,document_id=None,title='Test',body_markdown='학습 내용의 근거를 확인합니다.',url='https://docs.aws.amazon.com/test')]
    def ask(model,system,payload):
        row=json.loads(payload)['materials'][0]
        if target=='bad':return dict(supported=True,answer='답변입니다.',citations=[dict(code=row['code'],quote='존재하지 않는 근거입니다.')])
        if row['code']!=target:return dict(supported=False)
        return dict(supported=True,answer=row['body'],citations=[dict(code=target,quote=row['body'])])
    g=build(lambda q:rows('U01-S01'),ask,lambda q:rows('AWS-1'),lambda:rows('LOCAL-25'))
    out=g.invoke(dict(item={},question='테스트',quiz=False,followup=False,complex_query=False),{'configurable':{'thread_id':'t'}})['result']
    assert trace==expected and out['status']==status,(trace,out)
a=['U01-S01']
b=a+['LOCAL-25']
c=b+['AWS-1']
case(a[-1],a)
case(b[-1],b)
case(c[-1],c)
case(None,c,'insufficient')
case('bad',a,'invalid_source')
s=excerpt('x'*4000+'needle'+'z'*4000,'needle','test')
assert len(s)==3000 and 'needle' in s
print('PASS: 6 offline retrieval checks')
