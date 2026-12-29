"""PostgreSQL reserve procedure + metered LiteLLM adapter tests; no external API."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import os,re
from uuid import uuid4
import httpx
import psycopg
from psycopg.conninfo import conninfo_to_dict,make_conninfo
from sqlalchemy import create_engine,text
from sqlalchemy.orm import sessionmaker
from harness_backend.app.harness.postgres import Context,Reply,run_tutor
from metered_gateway import make_metered_model_call
from workflow import Blocked

base=os.environ['LANGGRAPH_TEST_DSN'];cfg=conninfo_to_dict(base)
if cfg.get('host') not in ('127.0.0.1','localhost','::1') or not (cfg.get('dbname','')=='lgtest' or cfg.get('dbname','').endswith('_test')) or cfg.get('options'):
    raise SystemExit('Explicit disposable local test database required')
schema='usage_'+uuid4().hex
dsn=make_conninfo(base,options='-csearch_path='+schema)
engine=create_engine('postgresql+psycopg://',connect_args={**cfg,'options':'-csearch_path='+schema})
sessions=sessionmaker(engine)
root=Path(__file__).parent/'harness_backend/alembic/versions'
ddl=(root/'0003_schema.sql').read_text()
user,other,model,sol,course=[uuid4() for _ in range(5)]
ctx=Context(user,uuid4(),uuid4(),uuid4().hex,uuid4().hex,model,'prompt-v1')
def sql(query,params=(),fetch=False):
    with psycopg.connect(dsn) as db:
        c=db.execute(query,params)
        return c.fetchone() if fetch else None
def setup():
    for table in ['users','courses','approvals']:sql(f'CREATE TABLE {table}(id uuid PRIMARY KEY)')
    sql('ALTER TABLE users ADD COLUMN is_active boolean NOT NULL DEFAULT true')
    for table in ['models','usage_limits','exam_sessions','harness_rules','harness_events','llm_usage']:
        sql(re.search(r'CREATE TABLE '+table+r' \(.*?\n\);',ddl,re.S).group())
    sql((root/'reserve_llm_usage.sql').read_text())
    sql("INSERT INTO users(id) VALUES(%s),(%s)",(user,other))
    sql("INSERT INTO courses VALUES(%s)",(course,))
    sql("INSERT INTO models(id,provider,model_id,alias,input_per_million,output_per_million) VALUES(%s,'openai','gpt-6-luna','luna',2,4),(%s,'openai','gpt-6.2-sol','sol',3,6)",(model,sol))
def fresh(uid=user,md=model):return replace(ctx,user_id=uid,model_id=md,request_id=uuid4(),call_id=uuid4().hex)
def call(c=None,step=1,n=5,out=5,generate=lambda *_:Reply('ok',3,2)):
    return run_tutor(sessions,c or fresh(),'S3',step=step,count_prompt=lambda _:n,generate=generate,model_output_capacity=out).rule
def direct(c=None,step=1,n=5,out=5):
    c=c or fresh()
    return sql("CALL reserve_llm_usage(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL::jsonb)",(c.user_id,c.request_id,c.thread_id,c.trace_id,c.call_id,c.model_id,step,n,out,c.prompt_version),True)[0]
def reset():
    sql('DELETE FROM llm_usage')
    sql('DELETE FROM usage_limits')
def run():
    setup()
    c=fresh()
    def generate(_,limit):
        # Reservation is committed, and provider work holds no user-row lock.
        with psycopg.connect(dsn) as db:
            db.execute("SET LOCAL lock_timeout='200ms'")
            db.execute('SELECT id FROM users WHERE id=%s FOR UPDATE',(user,))
            rec=db.execute('SELECT estimated,input_tokens,output_tokens,cost_usd FROM llm_usage WHERE call_id=%s',(c.call_id,)).fetchone()
            assert rec==(True,5,5,Decimal('0.00003'))
        assert limit==5
        # Change model price during inference; settlement must use original snapshot.
        sql('UPDATE models SET input_per_million=20,output_per_million=40 WHERE id=%s',(model,))
        return Reply('ok',3,2)
    assert call(c,generate=generate)=='allow'
    row=sql('SELECT input_tokens,output_tokens,estimated,input_per_million,output_per_million,cost_usd,latency_ms,prompt_version FROM llm_usage WHERE call_id=%s',(c.call_id,),True)
    assert row[:6]==(3,2,False,Decimal(2),Decimal(4),Decimal('0.000014')) and row[6]>=0 and row[7]=='prompt-v1',row
    assert call(c,generate=lambda *_:(_ for _ in ()).throw(AssertionError('duplicate generation')))=='duplicate'
    assert sql('SELECT count(*) FROM llm_usage',fetch=True)[0]==1
    print('PASS committed reservation, no I/O lock, actual token/cost settlement, price snapshot, duplicate')
    c=fresh();assert call(c,generate=lambda *_:1/0)=='provider_error'
    assert sql('SELECT estimated,input_tokens,output_tokens FROM llm_usage WHERE call_id=%s',(c.call_id,),True)==(True,5,5)
    c=fresh();assert call(c,generate=lambda *_:Reply('ok',8,6))=='allow'
    assert sql('SELECT estimated,input_tokens,output_tokens FROM llm_usage WHERE call_id=%s',(c.call_id,),True)==(False,8,6)
    c=fresh();assert call(c,generate=lambda *_:Reply('',2,5,False))=='provider_error'
    assert sql('SELECT estimated,input_tokens,output_tokens FROM llm_usage WHERE call_id=%s',(c.call_id,),True)==(False,2,5)
    assert sql("SELECT count(*) FROM harness_events WHERE stage='usage.usage_overrun' AND NOT blocked AND admin_alert",fetch=True)[0]==1
    assert direct(step=9)['rule']=='steps'
    assert direct(step=8,n=5000,out=8000)['rule']=='allow'
    assert direct(n=0,out=1)['rule']=='tokens'
    sql('UPDATE models SET active=false WHERE id=%s',(model,))
    assert direct()['rule']=='inactive_model'
    sql('UPDATE models SET active=true WHERE id=%s',(model,))
    exam=uuid4()
    sql("INSERT INTO exam_sessions(id,user_id,course_id,status,started_at) VALUES(%s,%s,%s,'open',now())",(exam,user,course))
    assert direct()['rule']=='exam' and call()=='exam'
    sql("UPDATE exam_sessions SET status='closed',ended_at=now() WHERE id=%s",(exam,))
    print('PASS unknown provider usage held, partial/overshoot actual metered, step/token/model/exam blocked')
    reset()
    # With 20/40 fixture prices, remaining USD 0.50 buys exactly 10,000
    # completion tokens after 5,000 prompt tokens; no artificial per-call cap.
    r=direct(n=5000,out=64000)
    assert r['rule']=='allow' and r['max_output_tokens']==10000,r
    assert Decimal(str(r['reserved_usd']))==Decimal('0.50'),r
    assert direct()['rule']=='quota'
    reset()
    # Former token-only limit must be ignored; $0.50 default still enforced exactly.
    sql("INSERT INTO usage_limits(scope,user_id,token_limit) VALUES('tutor_daily',%s,1)",(user,))
    r=direct(n=20000,out=2500)
    assert r['rule']=='allow' and Decimal(str(r['reserved_usd']))==Decimal('0.50'),r
    assert direct()['rule']=='quota'
    reset()
    sql("UPDATE models SET input_per_million=NULL WHERE id=%s",(model,))
    assert direct()['rule']=='price_unavailable'
    sql("UPDATE models SET input_per_million=20 WHERE id=%s",(model,))
    print('PASS default $0.50, legacy token limit ignored, missing prices denied')
    # If the provider reports more than the reservation, keep the valid paid response,
    # record actual cost and block the next request rather than hiding the response.
    sql("INSERT INTO usage_limits(scope,user_id,budget_usd) VALUES('tutor_daily',%s,0.0003)",(user,))
    c=fresh();assert call(c,generate=lambda *_:Reply('valid answer',10,10))=='allow'
    assert sql('SELECT cost_usd FROM llm_usage WHERE call_id=%s',(c.call_id,),True)[0]==Decimal('0.0006')
    assert direct()['rule']=='quota'
    reset()
    print('PASS provider overrun reconciled, valid answer kept, further calls blocked')
    sql("INSERT INTO usage_limits(scope,budget_usd) VALUES('tutor_daily',0.0003)")
    sql("INSERT INTO usage_limits(scope,user_id,budget_usd) VALUES('tutor_daily',%s,0.0006)",(user,))
    with ThreadPoolExecutor(8) as pool: rows=list(pool.map(lambda _:direct()['rule'],range(12)))
    assert rows.count('allow')==2 and rows.count('quota')==10,rows
    assert sql('SELECT sum(cost_usd) FROM llm_usage WHERE user_id=%s',(user,),True)[0]==Decimal('0.0006')
    assert direct(fresh(other))['rule']=='allow' and direct(fresh(other))['rule']=='quota'
    # Yesterday's records should not consume today's budget. KST day boundaries independent of session timezone.
    sql("UPDATE llm_usage SET created_at=date_trunc('day',clock_timestamp(),'Asia/Seoul')-interval '1 microsecond' WHERE user_id=%s",(user,))
    assert direct()['rule']=='allow'
    sql("UPDATE llm_usage SET created_at=date_trunc('day',clock_timestamp(),'Asia/Seoul') WHERE user_id=%s",(user,))
    assert direct()['rule']=='quota'
    print('PASS concurrent admission, per-user override, other user isolation, Seoul midnight boundary')
    reset()
    same=fresh()
    with ThreadPoolExecutor(8) as pool: rows=list(pool.map(lambda _:direct(same)['rule'],range(8)))
    assert rows.count('allow')==1 and rows.count('duplicate')==7,rows
    sql('UPDATE users SET is_active=false WHERE id=%s',(other,))
    try:direct(fresh(other))
    except psycopg.errors.InsufficientPrivilege:pass
    else:raise AssertionError('disabled account admitted')
    print('PASS concurrent duplicate call_id and disabled learner rejected')
    reset()
    # Use actual HTTP client contract via MockTransport, including system and RAG payload.
    bodies=[]; counted=[]
    def handler(req):
        import json
        body=json.loads(req.content);bodies.append(body)
        return httpx.Response(200,json={'usage':{'prompt_tokens':3,'completion_tokens':2},'choices':[{'finish_reason':'stop','message':{'content':'{"answer":"ok"}'}}]})
    def count(model,system,payload):
        counted.append((model,system,payload));return 5
    with httpx.Client(base_url='http://test.local',transport=httpx.MockTransport(handler)) as client:
        kwargs=dict(user_id=user,thread_id=ctx.thread_id,request_id=uuid4(),trace_id=ctx.trace_id,count_full_prompt=count,prompt_version='v1',model_output_limits={'gpt-6-luna':5,'gpt-6.2-sol':5})
        ask=make_metered_model_call(sessions,client,**kwargs)
        assert ask('gpt-6-luna','system','{"question":"S3","materials":"RAG"}')=={'answer':'ok'}
        assert ask('gpt-6.2-sol','system2','{"question":"SQL"}')=={'answer':'ok'}
        assert bodies[0]['max_completion_tokens']==5 and not bodies[0]['stream'] and 'RAG' in counted[0][2] and counted[0][1]=='system'
        retry=make_metered_model_call(sessions,client,**kwargs)
        try:retry('gpt-6-luna','system','{"question":"S3","materials":"RAG"}')
        except Blocked as e:assert e.rule=='duplicate'
        else:raise AssertionError('duplicate gateway call')
        assert len(bodies)==2
        for _ in range(6):ask('gpt-6-luna','system','{"question":"S3"}')
        try:ask('gpt-6-luna','system','{"question":"S3"}')
        except Blocked as e:assert e.rule=='steps'
        else:raise AssertionError('step limit')
        assert len(bodies)==8
    assert sql('SELECT count(*) FROM llm_usage WHERE NOT estimated',fetch=True)[0]==8
    print('PASS metered Luna/Sol gateway, whole prompt count, deterministic IDs and 8-call limit')
    reset()
    import asyncio
    from langgraph.checkpoint.memory import InMemorySaver
    from workflow import build,run_turn
    from test_workflow import LESSON,RAW
    responses=[]
    async def verify_graph():
        async def chat(q,previous):return LESSON
        def handler(req):
            responses.append(req)
            import json
            return httpx.Response(200,json={'usage':{'prompt_tokens':3,'completion_tokens':2},
                'choices':[{'finish_reason':'stop','message':{'content':json.dumps(RAW,ensure_ascii=False)}}]})
        with httpx.Client(base_url='http://test.local',transport=httpx.MockTransport(handler)) as client:
            ask=make_metered_model_call(sessions,client,user_id=user,thread_id=ctx.thread_id,request_id=uuid4(),trace_id=ctx.trace_id,count_full_prompt=count,prompt_version='v1',model_output_limits={'gpt-6-luna':5,'gpt-6.2-sol':5})
            g=build(saver=InMemorySaver(),chat=chat,ask=ask,exam_active=lambda:False)
            async def turn(action,**data):return await run_turn(g,thread_id=ctx.thread_id,owns_thread=lambda _:True,exam_active=lambda:False,action=action,**data)
            assert (await turn('chat',question='SQL'))['status']=='ok'
            sql("INSERT INTO usage_limits(scope,user_id,budget_usd) VALUES('tutor_daily',%s,0)",(user,))
            blocked=await turn('quiz_create')
            assert blocked['rule']=='quota' and not responses
            sql("UPDATE usage_limits SET budget_usd=0.50 WHERE user_id=%s",(user,))
            quiz=(await turn('quiz_create'))['quiz']
            assert len(responses)==1 and 'answer_key' not in quiz
            result=await turn('quiz_answer',quiz_id=quiz['id'],choice='A')
            assert result['correct'] and not result['official_score'] and len(responses)==1
    asyncio.run(verify_graph())
    print('PASS LangGraph quiz uses reservation; quota reaches learner, answer needs no AI call')
    reset()
    # Exercise actual longest graph route with the monetary procedure and native model capacity and variable monetary limit.
    import json
    from tutor import build as build_tutor
    calls=[];limits=[]
    def row(code):return dict(section_code=code,title='fixture',body_markdown='데이터베이스의 트랜잭션 설명입니다.',document_id=None,url='https://example.invalid')
    def longest(req):
        body=json.loads(req.content);sys=body['messages'][0]['content'];mdl=body['model']
        calls.append(mdl)
        assert body['max_completion_tokens']>4096
        limits.append(body['max_completion_tokens'])
        if '학습 범위 판정자' in sys:out={'kind':'general_it'}
        elif '범위 판정은 이미 통과' in sys and mdl=='gpt-6.2-sol':
            out={'supported':True,'answer':'트랜잭션은 작업의 단위입니다.'}
        else:out={'supported':False}
        return httpx.Response(200,json={'usage':{'prompt_tokens':5,'completion_tokens':2},
          'choices':[{'finish_reason':'stop','message':{'content':json.dumps(out,ensure_ascii=False)}}]})
    with httpx.Client(base_url='http://test.local',transport=httpx.MockTransport(longest)) as client:
        ask=make_metered_model_call(sessions,client,user_id=user,thread_id=ctx.thread_id,request_id=uuid4(),trace_id=ctx.trace_id,count_full_prompt=lambda *_:5000,prompt_version='v1',model_output_limits={'gpt-6-luna':32000,'gpt-6.2-sol':64000})
        g=build_tutor(lambda _:[row('U02-S01')],ask,local=lambda:[row('LOCAL-1')],external=lambda _:[row('AWS-1')],general_context='데이터베이스')
        result=g.invoke(dict(question='SQL에서 트랜잭션의 원리가 궁금해요',item={},followup=False,quiz=False,complex_query=False),{'configurable':{'thread_id':str(uuid4())}})['result']
        assert result['status']=='ok' and len(calls)==7,calls
        assert len(set(limits))>1,limits
    assert sql('SELECT count(*) FROM llm_usage WHERE NOT estimated',fetch=True)[0]==7
    print('PASS real 7-call longest graph with 5,000 input + variable native/budget output capacity, all settled')
    from metered_gateway import gateway_reply
    def mock_length(payload):
        return httpx.MockTransport(lambda req:httpx.Response(200,json={'usage':{'prompt_tokens':1,'completion_tokens':4096},'choices':[{'finish_reason':'length','message':{'content':payload}}]}))
    with httpx.Client(base_url='http://test.local',transport=mock_length('{"answer":"valid"}')) as client:
        assert gateway_reply(client,'gpt-6-luna','system','user',4096).complete
    with httpx.Client(base_url='http://test.local',transport=mock_length('{"answer":"unfinished')) as client:
        assert not gateway_reply(client,'gpt-6-luna','system','user',4096).complete
    print('PASS length-marked complete JSON accepted; genuinely truncated JSON rejected')
    reset()
    requests=[]
    long_answer='상세한 해설입니다. '*8000
    def provider_metadata(req):
        requests.append(req)
        if req.url.path=='/model/info':
            return httpx.Response(200,json={'data':[{'model_name':'gpt-6-luna','model_info':{'max_output_tokens':64000}}]})
        body=json.loads(req.content)
        assert body['max_completion_tokens']==10000
        return httpx.Response(200,json={'usage':{'prompt_tokens':5000,'completion_tokens':9000},'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'answer':long_answer},ensure_ascii=False)}}]})
    with httpx.Client(base_url='http://test.local',transport=httpx.MockTransport(provider_metadata)) as client:
        ask=make_metered_model_call(sessions,client,user_id=user,thread_id=ctx.thread_id,request_id=uuid4(),trace_id=ctx.trace_id,count_full_prompt=lambda *_:5000,prompt_version='v1')
        assert ask('gpt-6-luna','system','S3')['answer']==long_answer
    assert len(requests)==2
    assert sql('SELECT output_tokens,cost_usd FROM llm_usage WHERE NOT estimated',fetch=True)==(9000,Decimal('0.46'))
    print('PASS provider capacity lookup, 10,000-token dynamic allowance, 9,000-token response delivered in full')

if __name__=='__main__':
    with psycopg.connect(base,autocommit=True) as db:db.execute('CREATE SCHEMA '+schema)
    try:run()
    finally:
        engine.dispose()
        with psycopg.connect(base,autocommit=True) as db:db.execute('DROP SCHEMA '+schema+' CASCADE')
