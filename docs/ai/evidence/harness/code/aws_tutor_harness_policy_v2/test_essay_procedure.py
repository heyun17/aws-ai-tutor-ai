"""Run against a disposable local UTF8 *_test database. Uses actual shared table DDL."""
import copy, os, re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4
import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.types.json import Jsonb
from essay_grade_store import grade_submission

base=os.environ['LANGGRAPH_TEST_DSN']
cfg=conninfo_to_dict(base)
if cfg.get('host') not in ('127.0.0.1','localhost','::1') or not (cfg.get('dbname','')=='lgtest' or cfg.get('dbname','').endswith('_test')) or cfg.get('options'):
    raise SystemExit('Explicit disposable local test database required')
schema='essay_'+uuid4().hex
dsn=make_conninfo(base,options='-csearch_path='+schema+',public')
root=Path(__file__).parent/'harness_backend/alembic/versions'
ddl=(root/'0003_schema.sql').read_text()
learner,other,course,question,model= [uuid4() for _ in range(5)]
rubric=[dict(code='S3',points=4,description='객체 저장'),dict(code='EBS',points=4,description='블록 저장'),dict(code='USE',points=2,description='목적 비교')]
snap=dict(stem='S3와 EBS 차이?',kind='essay',rubric=rubric,model_answer='객체와 블록')
grade=dict(model='gpt-6.2-sol',score='8',max_score='10',reason='부분 충족',criteria=[
    dict(code=r['code'],score=str(s),points=str(r['points']),evidence='근거')
    for r,s in zip(rubric,[4,2,2])])
def execute(sql,params=(),fetch=False):
    with psycopg.connect(dsn) as db:
        cur=db.execute(sql,params)
        return cur.fetchone() if fetch else None
def answer(*, snapshot=None, submitted=True, exam=None):
    q,a=uuid4(),uuid4()
    execute('INSERT INTO exam_questions(id,user_id,question_id,max_score,snapshot,exam_session_id) VALUES(%s,%s,%s,10,%s,%s)',
            (q,learner,question,Jsonb(snap if snapshot is None else snapshot),exam))
    execute("INSERT INTO answers(id,exam_question_id,response,submitted_at) VALUES(%s,%s,%s,CASE WHEN %s THEN now() END)",(a,q,Jsonb('객체와 블록'),submitted))
    return a
def call(a, payload=grade, uid=learner, mid=model):
    return execute('CALL save_essay_grade(%s,%s,%s,%s,%s,%s,NULL::jsonb)',(a,uid,mid,uuid4(),'v1',Jsonb(payload)),True)[0]
def reject(a,payload=grade,uid=learner,mid=model):
    try: call(a,payload,uid,mid)
    except psycopg.Error: pass
    else: raise AssertionError('expected rejection')
    assert execute('SELECT count(*) FROM evaluations WHERE answer_id=%s',(a,),True)[0]==0
def setup():
    execute('CREATE TABLE users(id uuid PRIMARY KEY)')
    for table in ['courses','course_instructors','units','questions','grading_criteria','exam_sessions','exam_questions','answers','models','harness_rules','harness_events','appeals','approvals','evaluations','evaluation_details']:
        execute(re.search(r'CREATE TABLE '+table+r' \(.*?\n\);',ddl,re.S).group())
    for index in ['single_current_grade','single_initial_grade']:
        execute(re.search(r'CREATE UNIQUE INDEX '+index+r'.*?;',ddl).group())
    execute(re.search(r'CREATE FUNCTION validate_grade\(\).*?END \$\$;',ddl,re.S).group())
    execute(re.search(r'CREATE TRIGGER grade_guard .*?;',ddl,re.S).group())
    execute((root/'save_essay_grade.sql').read_text())
    execute('INSERT INTO users VALUES(%s),(%s)',(learner,other))
    execute("INSERT INTO courses(id,code,title) VALUES(%s,'test','test')",(course,))
    execute("INSERT INTO questions(id,course_id,source_type,kind,stem,max_score) VALUES(%s,%s,'manual','essay','test',10)",(question,course))
    execute("INSERT INTO models(id,provider,model_id,alias) VALUES(%s,'openai','gpt-6.2-sol','sol')",(model,))
    # Intentionally different live rubric: only issue-time snapshot must be used.
    execute("INSERT INTO grading_criteria(question_id,code,points,description) VALUES(%s,'LIVE',10,'changed')",(question,))
def run():
    setup()
    a=answer(); res=call(a)
    assert res['score']=='8' and res['max_score']=='10' and len(res['criteria'])==3 and not res['replayed']
    assert execute('SELECT count(*) FROM evaluation_details WHERE evaluation_id=%s',(res['evaluation_id'],),True)[0]==3
    assert execute('SELECT is_current FROM evaluations WHERE id=%s',(res['evaluation_id'],),True)[0]
    again=call(a,{})
    assert again['evaluation_id']==res['evaluation_id'] and again['replayed']
    print('PASS valid grade, issue-time snapshot, detail rows, idempotent replay')
    for change in ['over','negative','bad_total','bad_max','wrong_points','duplicate','missing','unknown','nan','missing_evidence','wrong_model']:
        b=copy.deepcopy(grade)
        if change=='over': b['criteria'][0]['score']='5'
        elif change=='negative': b['criteria'][0]['score']='-1'
        elif change=='bad_total': b['score']='9'
        elif change=='bad_max': b['max_score']='11'
        elif change=='wrong_points': b['criteria'][0]['points']='5'
        elif change=='duplicate': b['criteria'][1]=b['criteria'][0]
        elif change=='missing': b['criteria'].pop()
        elif change=='unknown': b['criteria'][0]['code']='unknown'
        elif change=='nan': b['criteria'][0]['score']='NaN'
        elif change=='missing_evidence': b['criteria'][0]['evidence']=''
        elif change=='wrong_model': b['model']='luna'
        reject(answer(),b)
    reject(answer(snapshot={**snap,'rubric':None}))
    reject(answer(snapshot={**snap,'kind':'mcq'}))
    reject(answer(submitted=False))
    reject(answer(),uid=other)
    reject(answer(),mid=uuid4())
    exam=uuid4()
    execute("INSERT INTO exam_sessions(id,user_id,course_id,status,started_at) VALUES(%s,%s,%s,'open',now())",(exam,learner,course))
    a=answer(exam=exam);reject(a)
    execute("UPDATE exam_sessions SET status='closed',ended_at=now() WHERE id=%s",(exam,))
    assert call(a)['score']=='8'
    print('PASS invalid criteria/points/totals/model, missing rubric, ownership, unsubmitted & active exam rejection')
    a=answer()
    with ThreadPoolExecutor(8) as pool: results=list(pool.map(lambda _:call(a),range(8)))
    assert len({r['evaluation_id'] for r in results})==1 and sum(not r['replayed'] for r in results)==1
    assert execute('SELECT count(*) FROM evaluation_details WHERE evaluation_id=%s',(results[0]['evaluation_id'],),True)[0]==3
    print('PASS eight concurrent saves -> one initial grade, three details')
    # Trigger a failure after the evaluation insert, proving whole transaction rollback.
    execute("CREATE FUNCTION forced_failure() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'forced detail failure'; END $$")
    execute("CREATE TRIGGER fail_detail BEFORE INSERT ON evaluation_details FOR EACH ROW EXECUTE FUNCTION forced_failure()")
    reject(answer())
    execute('DROP TRIGGER fail_detail ON evaluation_details')
    print('PASS forced detail insert failure -> no partial evaluation')
    a=answer();seen=[]
    def ask(m,*_):
        seen.append(m);return dict(criteria=grade['criteria'],reason=grade['reason'])
    def invoke():
        return grade_submission(dsn,answer_id=a,user_id=learner,model_id=model,request_id=uuid4(),prompt_version='v1',ask=ask,exam_active=lambda:False,quality_check=False)
    assert invoke()['score']=='8' and invoke()['replayed'] and seen==['gpt-6.2-sol']
    print('PASS LangGraph -> stored procedure -> database, retry skips Sol')
if __name__=='__main__':
    with psycopg.connect(base,autocommit=True) as db:db.execute('CREATE SCHEMA '+schema)
    try:run()
    finally:
        with psycopg.connect(base,autocommit=True) as db:db.execute('DROP SCHEMA '+schema+' CASCADE')
