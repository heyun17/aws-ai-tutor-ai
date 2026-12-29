import unittest,contextlib,io
from uuid import uuid4
from run_personas import *
def uid():return str(uuid4())
class FakeModel:
    def __init__(self):self.calls=[]
    def __call__(self,task,data):
        self.calls.append({'task':task.split(':')[0],'cost_usd':.0001})
        t=task.split(':')[0]
        if t=='plan':return {'notes':'notes','questions':['첫 학습 질문','두 번째 학습 질문']}
        if t=='followup':return {'question':'설명 더 해줘'}
        if t in ('mcq','exam'):
            assert all('answer_key' not in q and 'rubric' not in q for q in data['questions'])
            return {'choices':[{'n':q['n'],'choice':'A'} for q in data['questions']]}
        if t=='essay':
            assert set(data)=={'notes','stem','max_score'}
            return {'answer':'합성 답안'}
        if t=='appeal':return {'n':1,'reason':'테스트 채점 검토 요청'}
        if t=='quiz':return {'choice':'A'}
        if t=='block_review':return {'report':True}
        raise AssertionError(t)
class FakeAPI:
    def __init__(self,fail=False):
        self.units={u:uid() for u in UNITS};self.done=set();self.threads={};self.exam=None;self.quiz=uid();self.fail=fail;self.calls=[]
    def questions(self,n,exam=False):
        return [dict(**{'exam_question_id' if exam else 'id':uid()},stem='question',choices=[{'key':k,'text':k} for k in 'ABCD']) for _ in range(n)]
    def call(self,path,body=None):
        self.calls.append((path,body));code=200;r={}
        if path=='/api/v1/units':r={'items':[{'id':i,'code':u,'completed':u in self.done} for u,i in self.units.items()]}
        elif path=='/api/v1/progress':r={'summary':{'answered':len(self.done)*2,'completed_units':len(self.done)}}
        elif path.startswith('/api/v1/units/'):
            unitid=path.split('/')[4];u=next(u for u,i in self.units.items() if i==unitid)
            if path.endswith('/complete'):self.done.add(u)
            else:r={'title':u,'sections':[{'title':'section','body_markdown':'text'}]*10}
        elif path.startswith('/api/v1/questions?'):r={'items':self.questions(2)}
        elif path=='/api/v1/answers':r={'summary':{'answered':2,'correct':1},'items':[{'choice':'A','correct':False,'answer_key':'B','explanation':'feedback'}, {'choice':'A','correct':True,'answer_key':'A'}]}
        elif path=='/api/v1/ai/questions':r={'items':[{'id':uid(),'stem':'essay','max_score':5}]}
        elif path=='/api/v1/ai/grade':r={'status':'ok','answer_id':uid(),'score':'4','max_score':'5','criteria':[{'score':'4','points':'5'}]}
        elif path.startswith('/api/v1/appeals/'):r={'appeal_id':uid(),'status':'waiting_instructor'}
        elif path=='/api/v1/exams/start':
            self.exam=uid();r={'exam_id':self.exam,'resumed':False,'questions':self.questions(30,True)}
        elif path.endswith('/submit'):
            assert self.exam and len(body['answers'])==30
            self.exam=None;r={'status':'closed','score':{'correct':20,'total':30}}
        elif path=='/api/v1/diagnosis':r={'status':'ok'}
        elif path=='/api/v1/ai/chat':
            if self.fail:return 500,{},1
            if self.exam:return 409,{'error':{'code':'EXAM_ACTIVE'}},1
            thread=self.threads.setdefault(body['unit_id'],uid())
            if 'thread_id' in body:assert body['thread_id']==thread
            r=dict(status='ok',blocked=False,trace_id=uid(),thread_id=thread,answer='answer',sources=[{'title':'test'}])
            rule=dict(BOUNDARY).get(body['message'])
            if rule:r.update(status='blocked',blocked=True,rule_id=rule,event_id=uid())
            if body['action']=='quiz_create':r['quiz']={'id':self.quiz,'stem':'quiz','choices':[dict(key=k,text=k) for k in 'ABCD']}
            if body['action']=='quiz_answer':
                assert body['quiz_id']==self.quiz;r.update(correct=False,official_score=False,explanation='feedback')
        else:raise AssertionError(path)
        return code,r,1
class Test(unittest.TestCase):
    def test_all_five(self):
        for p in PROFILES:
            with self.subTest(persona=p['id']),contextlib.redirect_stdout(io.StringIO()):
                api=FakeAPI();m=FakeModel();report={};Run(api,m,p,report).run()
                self.assertEqual(report['status'],'completed')
                self.assertEqual(len(report['units']),5)
                self.assertEqual(len(report['essays']),len(ESSAYS[p['id']]))
                self.assertEqual(report['exam']['score']['total'],30)
                self.assertEqual(len([e for e in report['events'] if e['kind']=='chat' and e['expected']=='allowed' and e['question']]),16 if p['id']=='P05' else 15)
                if p['id'] in ('P04','P05'):self.assertEqual(len(report['appeals']),1)
                if p['id']=='P05':
                    self.assertEqual(len([e for e in report['events'] if e.get('expected')=='blocked']),7)
                    self.assertTrue(any(e.get('expected')=='exam' and e['result']=='PASS' for e in report['events']))
                self.assertNotIn('synthetic_answer',str(report))
    def test_server_stop(self):
        with contextlib.redirect_stdout(io.StringIO()):
            api=FakeAPI(True);r={}
            with self.assertRaisesRegex(Stop,'HTTP 500'):Run(api,FakeModel(),PROFILES[0],r).run()
            self.assertEqual(len([x for x in api.calls if x[0]=='/api/v1/ai/chat']),1)
            self.assertEqual(r['events'][-1]['http'],500)
    def test_existing_progress(self):
        with contextlib.redirect_stdout(io.StringIO()):
            api=FakeAPI();api.done.add('U01')
            with self.assertRaisesRegex(Stop,'fresh'):Run(api,FakeModel(),PROFILES[0],{}).run()
            self.assertEqual(len(api.calls),1)
    def test_answer_validation(self):
        items=FakeAPI().questions(2)
        for bad in ([{'n':1,'choice':'A'},{'n':1,'choice':'B'}],[{'n':1,'choice':'Z'},{'n':2,'choice':'A'}],[]):
            with self.assertRaises(Stop):validate_choices({'choices':bad},items)
    def test_public_projection(self):
        q=FakeAPI().questions(1)[0];q.update(answer_key='A',rubric='secret',model_answer='hidden')
        self.assertEqual(set(safe_questions([q],'id')[0]),{'n','stem','choices'})
if __name__=='__main__':unittest.main(verbosity=2)
