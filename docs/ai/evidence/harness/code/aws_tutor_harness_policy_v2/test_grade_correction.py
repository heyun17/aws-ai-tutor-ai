"""Actual PG + LangGraph checkpoint + dedicated MCP stdio integration; disposable DB only."""
import asyncio
import json
import re
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import psycopg
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from test_essay_procedure import (base,dsn,schema,root,ddl,execute,setup,answer,call,learner,other,course,model,grade,question)
from grade_review_store import GradeReviewStore,approval_lock
from grade_correction_mcp import call_correction,execute_correction
from hitl import build,start,resume
from grade_review_mcp import call_review,_call
from retrieval import MODEL

instructor,admin,unassigned=uuid4(),uuid4(),uuid4()
calls=[]; reads=[]
source_id=uuid4(); unrelated_id=uuid4()

def read_mcp(*args,**scope):
    reads.append(scope['approval_id'])
    return call_review(*args,**scope)

def embed_fixture(query):
    assert 'S3와 EBS' in query and '객체와 블록' not in query
    return [1.0]+[0.0]*1023
def mcp(*args,**scope):
    calls.append(scope['approval_id'])
    return call_correction(*args,**scope)
def create():
    a=answer();call(a)
    ap,p,t=uuid4(),uuid4(),uuid4()
    execute("INSERT INTO appeals(id,user_id,course_id,answer_id,reason,request_id,trace_id) VALUES(%s,%s,%s,%s,'재평가 요청',%s,'trace')",(ap,learner,course,a,uuid4()))
    execute("INSERT INTO approvals(id,appeal_id,course_id,instructor_id,thread_id) VALUES(%s,%s,%s,%s,%s)",(p,ap,course,instructor,t))
    repo=GradeReviewStore(dsn,approval_id=p,instructor_id=instructor,thread_id=t,model_id=model,prompt_version='v1',mcp_call=mcp,review_call=read_mcp,embed_query=embed_fixture)
    return a,p,t,repo
def current(a):return execute("SELECT score FROM evaluations WHERE answer_id=%s AND is_current",(a,),True)[0]
def count(p,action):return execute("SELECT count(*) FROM audit_logs WHERE approval_id=%s AND action=%s",(p,action),True)[0]
def deny(fn):
    try:fn()
    except (ValueError,PermissionError,psycopg.Error):pass
    else:raise AssertionError('Expected rejection')

def prepare():
    setup()
    execute("CREATE TABLE roles(id uuid PRIMARY KEY,name text UNIQUE NOT NULL)")
    execute("ALTER TABLE users ADD COLUMN role_id uuid REFERENCES roles(id), ADD COLUMN is_active boolean DEFAULT true")
    teacher,admin_role=uuid4(),uuid4()
    execute("INSERT INTO roles VALUES(%s,'instructor'),(%s,'admin')",(teacher,admin_role))
    execute("INSERT INTO users(id,role_id) VALUES(%s,%s),(%s,%s),(%s,%s)",(instructor,teacher,admin,admin_role,unassigned,teacher))
    execute("INSERT INTO course_instructors(course_id,instructor_id) VALUES(%s,%s),(%s,%s)",(course,instructor,course,admin))
    execute(re.search(r'CREATE TABLE audit_logs \(.*?\n\);',ddl,re.S).group())
    execute(re.search(r'CREATE FUNCTION validate_decision\(\).*?END \$\$;',ddl,re.S).group())
    execute(re.search(r'CREATE TRIGGER decision_guard .*?;',ddl,re.S).group())
    execute((root/'apply_grade_correction.sql').read_text())
    # Real pgvector, real shared table DDL, isolated fixture documents. Embedding vector is mocked.
    execute("CREATE TABLE chat_messages(id uuid PRIMARY KEY)")
    for table in ('sections','question_contents','documents','document_chunks','retrieval_logs'):
        execute(re.search(r'CREATE TABLE '+table+r' \(.*?\n\);',ddl,re.S).group())
    unit,section,extra,doc,emodel=[uuid4() for _ in range(5)]
    execute("INSERT INTO units(id,course_id,code,title,sort_order) VALUES(%s,%s,'U01','스토리지',1)",(unit,course))
    execute("INSERT INTO sections(id,unit_id,code,title,sort_order,body_markdown) VALUES(%s,%s,'U01-S01','저장소',1,'객체 저장과 블록 저장'),(%s,%s,'U01-S02','무관',2,'다른 내용')",(section,unit,extra,unit))
    execute("INSERT INTO question_contents(question_id,section_id) VALUES(%s,%s)",(question,section))
    execute("INSERT INTO documents(id,unit_id,code,version,title,object_key,status) VALUES(%s,%s,'D01',1,'스토리지 교재','fixture','ready')",(doc,unit))
    execute("INSERT INTO models(id,provider,model_id,alias) VALUES(%s,'bedrock',%s,'embed')",(emodel,MODEL))
    v=json.dumps([1.0]+[0.0]*1023)
    for cid,idx,code,body in ((source_id,0,'U01-S01','객체 저장과 블록 저장'),(unrelated_id,1,'U01-S02','무관한 자료')):
        execute("INSERT INTO document_chunks(id,document_id,unit_id,version,chunk_index,section_code,body,source,model_id,embedding) VALUES(%s,%s,%s,1,%s,%s,%s,'교재 D01',%s,%s::vector)",(cid,doc,unit,idx,code,body,emodel,v))

def proposal(m,system,payload):
    assert m=='gpt-6.2-sol'
    data=json.loads(payload)
    assert data['initial_grade']['score']=='8' and len(data['initial_grade']['criteria'])==3
    assert data['answer']=='객체와 블록' and data['rubric'][0]['code']=='S3'
    assert [x['chunk_id'] for x in data['sources']]==[str(source_id)],data
    rows=[dict(x,answer_quote='객체와 블록',citations=[dict(chunk_id=str(source_id),quote='객체 저장과 블록 저장')]) for x in grade['criteria']];rows[1]['score']='3'
    return dict(criteria=rows,reason='재평가 9점 제안')
def direct(p,t,actor=instructor):
    return execute_correction(dsn,approval_id=p,instructor_id=actor,thread_id=t,request_id=uuid4(),trace_id=str(uuid4()))
async def graph_tests():
    a,p,t,repo=create()
    deny(lambda:direct(p,t)); assert current(a)==8
    for actor in (unassigned,admin,other):
        invalid=GradeReviewStore(dsn,approval_id=p,instructor_id=actor,thread_id=t,model_id=model,prompt_version='v1')
        deny(lambda:invalid.authorize_start(p,t))
        deny(lambda:direct(p,t,actor))
    deny(lambda:direct(p,uuid4()))
    assert current(a)==8
    async with AsyncPostgresSaver.from_conn_string(base) as saver:
        await saver.setup()
        g=build(saver=saver,repository=repo,ask=proposal,kind='grade')
        async with approval_lock(repo):
            assert (await start(g,approval_id=p,thread_id=t,authorize_start=repo.authorize_start))['status']=='pending'
    assert current(a)==8 and not calls
    assert execute("SELECT score FROM evaluations WHERE approval_id=%s AND stage='recheck' AND NOT is_current",(p,),True)[0]==9
    assert reads==[p]
    assert execute("SELECT count(*) FROM retrieval_logs WHERE request_id=%s AND used AND chunk_id=%s",(repo.request_id,source_id),True)[0]==1
    assert execute("SELECT count(*) FROM retrieval_logs WHERE chunk_id=%s",(unrelated_id,),True)[0]==0
    ev=execute("SELECT d.evidence FROM evaluation_details d JOIN evaluations e ON e.id=d.evaluation_id WHERE e.approval_id=%s LIMIT 1",(p,),True)[0]
    assert '답안 인용: 객체와 블록' in ev and '자료 인용: 객체 저장과 블록 저장' in ev and str(source_id) in ev
    print('PASS read-only MCP original answer + initial rubric grade, scoped actual pgvector RAG, evidence persisted, official 8 until approval')
    try:
        await _call(dsn,dict(approval_id=p,instructor_id=instructor,thread_id=t),requested_id=uuid4())
    except ConnectionError:pass
    else:raise AssertionError('MCP allowed wrong approval')
    try:
        await _call(dsn,dict(approval_id=p,instructor_id=admin,thread_id=t))
    except ConnectionError:pass
    else:raise AssertionError('MCP allowed administrator')
    # Recreate graph/checkpointer, then approve a teacher-selected 10 (not AI proposal 9).
    d=dict(decision='correct',corrected_score=10,reason='강사 근거 확인')
    deny(lambda:repo.authorize_resume(p,t,{**d,'corrected_score':11}))
    async with AsyncPostgresSaver.from_conn_string(base) as saver:
        g=build(saver=saver,repository=repo,ask=proposal,kind='grade')
        async with approval_lock(repo):
            r=await resume(g,approval_id=p,thread_id=t,decision=d,authorize_resume=repo.authorize_resume)
            r2=await resume(g,approval_id=p,thread_id=t,decision=d,authorize_resume=repo.authorize_resume)
    assert r==r2 and r['score']=='10' and current(a)==10 and calls==[p]
    assert count(p,'grade.correct')==1
    assert execute("SELECT count(*) FROM evaluations WHERE answer_id=%s",(a,),True)[0]==3
    assert execute("SELECT count(*) FROM evaluation_details d JOIN evaluations e ON e.id=d.evaluation_id WHERE e.answer_id=%s",(a,),True)[0]==6
    assert execute("SELECT applied_at IS NOT NULL FROM approvals WHERE id=%s",(p,),True)[0]
    deny(lambda:repo.authorize_resume(p,t,{**d,'corrected_score':9}))
    print('PASS new graph resumes, actual MCP applies instructor 10, preserves initial/recheck, duplicate resume no second call')
    b,p2,t2,repo2=create()
    async with AsyncPostgresSaver.from_conn_string(base) as saver:
        g=build(saver=saver,repository=repo2,ask=proposal,kind='grade')
        async with approval_lock(repo2):
            await start(g,approval_id=p2,thread_id=t2,authorize_start=repo2.authorize_start)
            dm=dict(decision='maintain',reason='기존 점수 타당')
            rr=await resume(g,approval_id=p2,thread_id=t2,decision=dm,authorize_resume=repo2.authorize_resume)
            assert rr==await resume(g,approval_id=p2,thread_id=t2,decision=dm,authorize_resume=repo2.authorize_resume)
    assert rr['score']=='8' and current(b)==8 and calls==[p] and count(p2,'grade.maintain')==1
    deny(lambda:direct(p2,t2))
    print('PASS maintain no MCP, no score change, one audit')
    # Simulate loss of the MCP response after DB commit, then restart the graph.
    c,p3,t3,repo3=create()
    def lost_response(*args,**scope):
        mcp(*args,**scope)
        raise RuntimeError('simulated post-commit response loss')
    repo3.mcp_call=lost_response
    async with AsyncPostgresSaver.from_conn_string(base) as saver:
        g=build(saver=saver,repository=repo3,ask=proposal,kind='grade')
        async with approval_lock(repo3):
            await start(g,approval_id=p3,thread_id=t3,authorize_start=repo3.authorize_start)
            try:await resume(g,approval_id=p3,thread_id=t3,decision=d,authorize_resume=repo3.authorize_resume)
            except RuntimeError as e:assert 'simulated post-commit' in str(e)
            else:raise AssertionError('expected simulated failure')
    assert current(c)==10 and count(p3,'grade.correct')==1
    repo3.mcp_call=mcp
    async with AsyncPostgresSaver.from_conn_string(base) as saver:
        g=build(saver=saver,repository=repo3,ask=proposal,kind='grade')
        async with approval_lock(repo3):
            rr=await resume(g,approval_id=p3,thread_id=t3,decision=d,authorize_resume=repo3.authorize_resume)
    assert rr['score']=='10' and count(p3,'grade.correct')==1 and calls.count(p3)==1
    print('PASS lost MCP response after commit -> checkpoint resume reuses stored result, no second call')
    for mode in ('fabricated_answer','unknown_source','fabricated_source','no_source','mcp_failure'):
        a,ap,th,rp=create()
        def invalid(m,system,payload):
            result=proposal(m,system,payload)
            if mode=='fabricated_answer':result['criteria'][0]['answer_quote']='존재하지 않는 답변'
            elif mode=='unknown_source':result['criteria'][0]['citations'][0]['chunk_id']=str(unrelated_id)
            elif mode=='fabricated_source':result['criteria'][0]['citations'][0]['quote']='없는 자료'
            else:raise AssertionError('LLM must not run without evidence')
            return result
        if mode=='no_source':execute("UPDATE documents SET status='pending'")
        if mode=='mcp_failure':rp.review_call=lambda *_a,**_k:(_ for _ in ()).throw(ConnectionError('unavailable'))
        async with AsyncPostgresSaver.from_conn_string(base) as saver:
            g=build(saver=saver,repository=rp,ask=invalid,kind='grade')
            async with approval_lock(rp):
                assert (await start(g,approval_id=ap,thread_id=th,authorize_start=rp.authorize_start))['status']=='pending'
                state=await g.aget_state({'configurable':{'thread_id':str(th)}})
                assert state.values['assessment']['status']=='defer',state.values
        assert current(a)==8 and execute("SELECT count(*) FROM evaluations WHERE approval_id=%s",(ap,),True)[0]==0
        if mode=='no_source':execute("UPDATE documents SET status='ready'")
    print('PASS fabricated answer/source, out-of-scope source, unavailable RAG/MCP -> defer and instructor still required')

def database_tests():
    a,p,t,repo=create()
    execute("UPDATE approvals SET instructor_id=%s WHERE id=%s",(admin,p))
    deny(lambda:direct(p,t,admin))
    deny(lambda:GradeReviewStore(dsn,approval_id=p,instructor_id=admin,thread_id=t,model_id=model,prompt_version='v1').authorize_start(p,t))
    assert current(a)==8
    print('PASS even an erroneously assigned admin cannot approve')
    a,p,t,repo=create()
    execute("UPDATE approvals SET decision='correct',reason='승인',corrected_score=9,decided_at=now() WHERE id=%s",(p,))
    with ThreadPoolExecutor(8) as pool: rows=list(pool.map(lambda _:direct(p,t),range(8)))
    assert len({r['evaluation_id'] for r in rows})==1 and current(a)==9 and count(p,'grade.correct')==1
    print('PASS eight simultaneous procedure calls -> one score change and audit')
    a,p,t,repo=create()
    execute("UPDATE approvals SET decision='correct',reason='승인',corrected_score=9,decided_at=now() WHERE id=%s",(p,))
    execute("CREATE FUNCTION fail_audit() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'forced audit failure'; END $$")
    execute("CREATE TRIGGER fail_audit BEFORE INSERT ON audit_logs FOR EACH ROW EXECUTE FUNCTION fail_audit()")
    deny(lambda:direct(p,t))
    assert current(a)==8 and count(p,'grade.correct')==0
    assert execute("SELECT applied_at IS NULL FROM approvals WHERE id=%s",(p,),True)[0]
    assert execute("SELECT count(*) FROM evaluations WHERE approval_id=%s AND stage='final'",(p,),True)[0]==0
    execute("DROP TRIGGER fail_audit ON audit_logs")
    assert direct(p,t)['score']=='9' and count(p,'grade.correct')==1
    print('PASS failed audit rolls back grade and applied_at; retry succeeds')
if __name__=='__main__':
    with psycopg.connect(base,autocommit=True) as db:db.execute('CREATE SCHEMA '+schema)
    try:
        prepare();asyncio.run(graph_tests());database_tests()
    finally:
        with psycopg.connect(base,autocommit=True) as db:db.execute('DROP SCHEMA '+schema+' CASCADE')
