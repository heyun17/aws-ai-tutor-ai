"""Actual PostgreSQL checkpoint test, only against an explicitly set disposable test DB."""
import asyncio,os,sys,json
import psycopg
from uuid import uuid4
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from workflow import build,run_turn
from hitl import build as hitl_build,start,resume
from test_workflow import LESSON,RAW

DSN=os.environ['LANGGRAPH_TEST_DSN']
from psycopg.conninfo import conninfo_to_dict
conn=conninfo_to_dict(DSN)
if conn.get('host') not in ('127.0.0.1','localhost','::1') or not (conn.get('dbname','')=='lgtest' or conn.get('dbname','').endswith('_test')):
    raise SystemExit('Use a disposable local database named lgtest or *_test')
async def run():
    tid=str(uuid4());aid=str(uuid4());approval_thread=str(uuid4());grade_approval=str(uuid4());grade_thread=str(uuid4())
    async def chat(question,previous):return LESSON
    def quiz_ask(*_):return RAW
    class Repo:
        def review_data(self,id,kind):return dict(masked_input='SQL 질문',rule='injection',reason='test') if kind=='guardrail' else dict(stem='S3?',answer='객체 저장',rubric=[dict(code='C1',points=2)])
        def record_assessment(self,id,result):pass
        def apply_decision(self,id,kind,d):
            with psycopg.connect(DSN) as db:
                db.execute('INSERT INTO lg_test_effects(approval_id,decision) VALUES (%s,%s) ON CONFLICT DO NOTHING',(id,d['decision']))
                return dict(decision=db.execute('SELECT decision FROM lg_test_effects WHERE approval_id=%s',(id,)).fetchone()[0])
    repo=Repo()
    with psycopg.connect(DSN) as db:
        db.execute('CREATE TABLE IF NOT EXISTS lg_test_effects(approval_id uuid PRIMARY KEY,decision text NOT NULL)')
    def grade(model,*_):
        assert model=='gpt-6.2-sol'
        return dict(criteria=[dict(code='C1',score=2,evidence='설명 충족')],reason='충족')
    def judge(model,*_):
        assert model=='gpt-6.2-sol'
        return dict(verdict='false_positive',reason='정상적인 질문')
    async with AsyncPostgresSaver.from_conn_string(DSN) as saver:
        await saver.setup()
        graph=build(saver=saver,chat=chat,ask=quiz_ask,exam_active=lambda:False)
        async def turn(action,**kwargs):
            return await run_turn(graph,thread_id=tid,owns_thread=lambda t:t==tid,exam_active=lambda:False,action=action,**kwargs)
        assert (await turn('chat',question='SELECT 설명'))['status']=='ok'
        q=(await turn('quiz_create'))['quiz']
        assert set(q)=={'id','stem','choices'}
        h=hitl_build(saver=saver,repository=repo,ask=judge,kind='guardrail')
        assert (await start(h,approval_id=aid,thread_id=approval_thread,authorize_start=lambda *_:True))['status']=='pending'
        grade_graph=hitl_build(saver=saver,repository=repo,ask=grade,kind='grade')
        assert (await start(grade_graph,approval_id=grade_approval,thread_id=grade_thread,authorize_start=lambda *_:True))['status']=='pending'
    # New graph and entirely new database connection, simulating loss/replacement of worker.
    async with AsyncPostgresSaver.from_conn_string(DSN) as saver:
        graph=build(saver=saver,chat=chat,ask=quiz_ask,exam_active=lambda:False)
        out=await run_turn(graph,thread_id=tid,owns_thread=lambda t:t==tid,exam_active=lambda:False,action='quiz_answer',quiz_id=q['id'],choice='A')
        assert out['correct'] and not out['official_score']
        h=hitl_build(saver=saver,repository=repo,ask=judge,kind='guardrail')
        assert (await resume(h,approval_id=aid,thread_id=approval_thread,decision={},authorize_resume=lambda *_:dict(decision='improper')))['decision']=='improper'
        grade_graph=hitl_build(saver=saver,repository=Repo(),ask=grade,kind='grade')
        for _ in range(2):
            assert (await resume(grade_graph,approval_id=grade_approval,thread_id=grade_thread,decision={},authorize_resume=lambda *_:dict(decision='maintain')))['decision']=='maintain'
    with psycopg.connect(DSN) as db:
        count=db.execute('SELECT count(*) FROM lg_test_effects WHERE approval_id IN (%s,%s)',(aid,grade_approval)).fetchone()[0]
        assert count==2
    print('PASS: actual PostgreSQL checkpointer; quiz, both HITL paths, duplicate-resume test effect once')

if __name__=='__main__':
    asyncio.run(run())
