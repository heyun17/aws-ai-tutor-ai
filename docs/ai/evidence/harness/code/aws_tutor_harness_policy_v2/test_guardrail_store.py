"""Disposable real PostgreSQL test; never contacts model provider."""
import asyncio,re
from uuid import uuid4
import psycopg
from langgraph.checkpoint.memory import InMemorySaver
from test_essay_procedure import base,dsn,schema,root,ddl,execute,setup,learner,other,course
from guardrail_store import event_writer, file_appeal, GuardrailStore,replay_once
from hitl import build,start,resume

def main():
    setup()
    execute("CREATE TABLE roles(id uuid PRIMARY KEY,name text UNIQUE NOT NULL)")
    execute("ALTER TABLE users ADD COLUMN role_id uuid REFERENCES roles(id), ADD COLUMN display_name text DEFAULT '학습자', ADD COLUMN is_active boolean DEFAULT true")
    teacher,student,admin_role,admin,instructor= [uuid4() for _ in range(5)]
    execute("INSERT INTO roles VALUES(%s,'instructor'),(%s,'student'),(%s,'admin')",(teacher,student,admin_role))
    execute("UPDATE users SET role_id=%s",(student,))
    execute("INSERT INTO users(id,role_id) VALUES(%s,%s),(%s,%s)",(instructor,teacher,admin,admin_role))
    execute("INSERT INTO course_instructors(course_id,instructor_id) VALUES(%s,%s)",(course,instructor))
    for table in ['sections','chat_sessions','audit_logs']:
        execute(re.search(r'CREATE TABLE '+table+r' \(.*?\n\);',ddl,re.S).group())
    execute("ALTER TABLE harness_events ADD FOREIGN KEY(approval_id) REFERENCES approvals(id)")
    execute((root/'harness_review.sql').read_text())
    unit,thread=uuid4(),uuid4()
    execute("INSERT INTO units(id,course_id,code,title,sort_order) VALUES(%s,%s,'U01','Test',1)",(unit,course))
    execute("INSERT INTO chat_sessions(id,user_id,unit_id) VALUES(%s,%s,%s)",(thread,learner,unit))
    async def scenario():
        events=[]
        for _ in range(3):
            w=event_writer(dsn,user_id=learner,thread_id=thread,course_id=course,request_id=uuid4(),trace_id=uuid4())
            e=w(rule='answer_request',masked_input='학습자 보안 방어법? a@example.invalid')
            assert execute("SELECT masked_input FROM harness_events WHERE id=%s",(e,),True)[0]=='[MASKED] 보안 방어법? [MASKED]'
            a=file_appeal(dsn,event_id=e,user_id=learner,request_id=uuid4(),instructor_id=instructor)
            assert file_appeal(dsn,event_id=e,user_id=learner,request_id=uuid4(),instructor_id=instructor)==a
            try:file_appeal(dsn,event_id=e,user_id=other,request_id=uuid4(),instructor_id=instructor)
            except PermissionError:pass
            else:raise AssertionError('wrong student')
            store=GuardrailStore(dsn,approval_id=a['id'],instructor_id=instructor,thread_id=a['thread_id'],request_id=uuid4(),trace_id=uuid4())
            g=build(saver=InMemorySaver(),repository=store,ask=lambda *_:{'verdict':'false_positive','reason':'교육적 질문'},kind='guardrail')
            assert (await start(g,approval_id=a['id'],thread_id=a['thread_id'],authorize_start=store.authorize_start))['status']=='pending'
            result=await resume(g,approval_id=a['id'],thread_id=a['thread_id'],decision={'decision':'false_positive','reason':'정상 학습'},authorize_resume=store.authorize_resume)
            assert result['decision']=='false_positive'
            assert (await resume(g,approval_id=a['id'],thread_id=a['thread_id'],decision={'decision':'false_positive','reason':'정상 학습'},authorize_resume=store.authorize_resume))==result
            events.append((e,a))
            assert execute("SELECT admin_alert FROM harness_events WHERE id=%s",(e,),True)[0]==(len(events)>=3)
        assert execute("SELECT count(*) FROM approvals WHERE decision='improper'",fetch=True)[0]==3
        assert execute("SELECT count(*) FROM audit_logs WHERE action='guardrail.decision'",fetch=True)[0]==3
        calls=[]
        def generate(**kw):calls.append(kw);return {'status':'ok','answer':'방어법 설명'}
        a=events[-1][1]
        assert replay_once(dsn,approval_id=a['id'],user_id=learner,generate=generate)['status']=='completed'
        assert replay_once(dsn,approval_id=a['id'],user_id=learner,generate=generate)['status']=='completed'
        assert len(calls)==1 and calls[0]['exception_rule']=='answer_request'
        print('PASS real PostgreSQL: masked content, ownership, approval interruption/resume, idempotent reports/decisions/replays')
    asyncio.run(scenario())
if __name__=='__main__':
    with psycopg.connect(base,autocommit=True) as db:db.execute('CREATE SCHEMA '+schema)
    try:main()
    finally:
        with psycopg.connect(base,autocommit=True) as db:db.execute('DROP SCHEMA '+schema+' CASCADE')
