"""Fixed-bank essay issuance and Sol grading; authenticated HTTP adapter."""
from uuid import UUID, uuid4
from decimal import Decimal
from pathlib import Path
import os, time, json
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from sqlalchemy.engine import make_url
import httpx
from .engine.essay_grade_store import grade_submission
from .engine.trace_hooks import operation, trace_context
from .engine.policy import inspect_text, checked_question

class EssayError(Exception):
    def __init__(self,status,code,message):
        self.status,self.code,self.message=status,code,message

def db_dsn():
    # psycopg needs a PostgreSQL URI, not a SQLAlchemy driver-qualified URL.
    url=make_url(os.environ['DATABASE_URL'])
    return url.set(drivername='postgresql').render_as_string(hide_password=False)

def connect(dsn):return psycopg.connect(dsn,row_factory=dict_row)
def active_exam(db,user):
    return bool(db.execute("""SELECT 1 FROM exam_sessions WHERE user_id=%s AND status='open'
       AND ended_at IS NULL AND (expires_at IS NULL OR expires_at+interval '30 seconds'>clock_timestamp()) LIMIT 1""",(user,)).fetchone())
def lock_exam_state(db,user):
    # Same key as the LMS exam-service start/submit transaction.
    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",('exam:'+str(user),))

def authorize_learner(db,user,lock=False):
    if lock:lock_exam_state(db,user)
    row=db.execute("""SELECT u.display_name FROM users u JOIN roles r ON r.id=u.role_id
       WHERE u.id=%s AND u.is_active AND r.name='student'"""+(" FOR UPDATE OF u" if lock else ""),(user,)).fetchone()
    if not row:raise EssayError(403,'FORBIDDEN','학습자 권한이 필요합니다.')
    if active_exam(db,user):raise EssayError(409,'EXAM_ACTIVE','모의시험 중에는 AI 학습 기능을 이용할 수 없습니다.')
    return row['display_name']

def completed_unit(db,user,unit):
    return db.execute("""SELECT 1 FROM learning_progress WHERE user_id=%s AND unit_id=%s
       AND section_id IS NULL AND completed_at IS NOT NULL""",(user,unit)).fetchone()

def _snapshot(db,row):
    rules=db.execute("""SELECT code,points,description,accepted,not_accepted FROM grading_criteria
         WHERE question_id=%s ORDER BY code""",(row['id'],)).fetchall()
    if not rules or sum(r['points'] for r in rules)!=row['max_score']:
        raise EssayError(503,'RUBRIC_UNAVAILABLE','채점 기준을 확인할 수 없습니다.')
    # Preserve the exact issue-time rubric and answer internally; neither is disclosed before grading.
    rubric=[{**r,'points':str(r['points'])} for r in rules]
    return dict(kind='essay',stem=row['stem'],code=row['code'],model_answer=row['model_answer'] or '',rubric=rubric)

def issue_essays(dsn,user,unit):
    with connect(dsn) as db:
        authorize_learner(db,user,True)
        if not db.execute('SELECT 1 FROM units WHERE id=%s',(unit,)).fetchone():
            raise EssayError(404,'UNIT_NOT_FOUND','단원을 찾을 수 없습니다.')
        if not completed_unit(db,user,unit):
            raise EssayError(403,'UNIT_NOT_COMPLETED','학습 완료 단원에서만 서술형 문제를 풀 수 있습니다.')
        bank=db.execute("""SELECT id,code,stem,model_answer,max_score FROM questions
            WHERE unit_id=%s AND kind='essay' AND source_type='manual'
            ORDER BY code LIMIT 2""",(unit,)).fetchall()
        items=[]
        # Confirmed policy B: each reissue is a new attempt, even for the same bank question.
        # Never overwrite/delete previous issued items, answers, or evaluations.
        for q in bank:
            snap=_snapshot(db,q)
            issued=db.execute("""INSERT INTO exam_questions(user_id,question_id,max_score,snapshot)
               VALUES(%s,%s,%s,%s) RETURNING id""",(user,q['id'],q['max_score'],Jsonb(snap))).fetchone()['id']
            # Confirmed 2026-12-22: before submission disclose only the stem and total points.
            items.append(dict(id=str(issued),question_id=str(issued),code=q['code'],stem=q['stem'],
                max_score=float(q['max_score'])))
        return {'items':items}

def provider(dsn,user,request,trace,model_row,*,feature="essay_grade",authorize=None,approval_id=None,thread_id=None,prompt_version="essay-v2"):
    """Meter formal grading independently from the student tutoring quota."""
    base=(os.getenv('LITELLM_BASE_URL') or os.getenv('LITELLM_URL') or '').rstrip('/')
    if base.endswith('/v1'):base=base[:-3]
    key=os.getenv('LITELLM_API_KEY') or os.getenv('LITELLM_MASTER_KEY')
    if not base or not key:raise EssayError(503,'AI_NOT_READY','AI 채점 연결이 준비되지 않았습니다.')
    if model_row['input_per_million'] is None or model_row['output_per_million'] is None:
        raise EssayError(503,'AI_PRICE_NOT_READY','AI 채점 단가가 설정되지 않았습니다.')
    ordinal=0
    @operation("model.call",model="gpt-6.2-sol",task=feature)
    def ask(model,system,payload):
        nonlocal ordinal
        if model!='gpt-6.2-sol':raise ValueError('Unexpected grading model')
        if authorize is not None:authorize()
        else:
            with connect(dsn) as db:authorize_learner(db,user)
        ordinal+=1;call_id=f'{request}:{feature}:{ordinal}';started=time.monotonic()
        # No retry: usage failures are not silently counted as zero-cost success.
        with httpx.Client(base_url=base,headers={'Authorization':'Bearer '+key},timeout=90,trust_env=False) as client:
            try:
                resp=client.post('/v1/chat/completions',json=dict(model=model,messages=[
                    dict(role='system',content=system),dict(role='user',content=payload)],
                    reasoning_effort='low',response_format={'type':'json_object'}))
                resp.raise_for_status();obj=resp.json();usage=obj['usage']
                n,o=usage['prompt_tokens'],usage['completion_tokens']
                if type(n) is not int or type(o) is not int or min(n,o)<0:raise ValueError('Missing usage')
            except (httpx.HTTPError,ValueError,KeyError,TypeError) as e:
                raise ConnectionError('Formal grading call or usage unavailable') from None
        cost=(Decimal(n)*model_row['input_per_million']+Decimal(o)*model_row['output_per_million'])/1000000
        with connect(dsn) as db:
            db.execute("""INSERT INTO llm_usage(request_id,trace_id,user_id,model_id,call_id,feature,input_tokens,output_tokens,
              input_per_million,output_per_million,cost_usd,estimated,latency_ms,prompt_version,approval_id,thread_id)
              VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,false,%s,%s,%s,%s)""",
              (request,str(trace),user,model_row['id'],call_id,feature,n,o,model_row['input_per_million'],model_row['output_per_million'],cost,int((time.monotonic()-started)*1000),prompt_version,approval_id,thread_id))
        try:
            choice=obj['choices'][0]
            if choice['finish_reason']!='stop':raise ValueError('Incomplete')
            return json.loads(choice['message']['content'])
        except (KeyError,IndexError,TypeError,ValueError):
            raise ValueError('Incomplete or invalid grading response') from None
    return ask

def submit_essay(dsn,user,issued_id,answer,request,trace,*,ask_factory=provider):
    if not isinstance(answer,str) or not answer.strip():raise EssayError(400,'EMPTY_ANSWER','답안을 입력하세요.')
    # Idempotency is scoped to the issued item, not the bank question. A new issue
    # can be graded again; replay of an already graded submission reuses its result.
    # Prevent simultaneous duplicate model calls for the same issued item.
    with psycopg.connect(dsn,autocommit=True) as lock:
        lock.execute("SELECT pg_advisory_lock(hashtextextended(%s,0))",('essay:'+str(issued_id),))
        try:
            with connect(dsn) as db:
                name=authorize_learner(db,user,True)
                issued=db.execute("""SELECT q.id,q.snapshot,q.max_score,b.unit_id FROM exam_questions q
                   JOIN questions b ON b.id=q.question_id
                   WHERE q.id=%s AND q.user_id=%s AND q.exam_session_id IS NULL
                     AND q.snapshot->>'kind'='essay' AND b.kind='essay'""",(issued_id,user)).fetchone()
                if not issued:raise EssayError(404,'QUESTION_NOT_FOUND','출제된 문항을 찾을 수 없습니다.')
                if not completed_unit(db,user,issued['unit_id']):raise EssayError(403,'UNIT_NOT_COMPLETED','완료 단원이 아닙니다.')
                with checked_question(names=(name,)):
                    checked=inspect_text(answer,output=False,exam_active=False)
                if checked.blocked:raise EssayError(400,'ANSWER_BLOCKED','제출할 수 없는 정보가 답안에 포함되어 있습니다.')
                rows=db.execute("""SELECT id,response FROM answers WHERE exam_question_id=%s AND submitted_at IS NOT NULL
                        ORDER BY submitted_at,id LIMIT 2""",(issued_id,)).fetchall()
                if len(rows)>1:raise EssayError(409,'AMBIGUOUS_ANSWER','중복된 제출 기록을 확인해야 합니다.')
                if rows:
                    if rows[0]['response']!=checked.text:raise EssayError(409,'ALREADY_SUBMITTED','이미 제출한 문항입니다. 새 문항을 받아 주세요.')
                    aid=rows[0]['id']
                else:
                    aid=db.execute("""INSERT INTO answers(exam_question_id,response,submitted_at,request_id)
                        VALUES(%s,%s,now(),%s) RETURNING id""",(issued_id,Jsonb(checked.text),request)).fetchone()['id']
                prior=db.execute("SELECT model_id FROM evaluations WHERE answer_id=%s AND stage='initial'",(aid,)).fetchone()
                models=[{'id':prior['model_id']}] if prior else db.execute("""SELECT id,input_per_million,output_per_million FROM models WHERE active
                    AND (model_id='gpt-6.2-sol' OR alias='gpt-6.2-sol')""").fetchall()
                if len(models)!=1:raise EssayError(503,'AI_MODEL_NOT_READY','Sol 채점 모델이 설정되지 않았습니다.')
                model=models[0]
            def exam_active():
                with connect(dsn) as db:return active_exam(db,user)
            with trace_context(request_id=request,trace_id=trace,user_id=user), checked_question(names=(name,)):
                ask=(lambda *_: (_ for _ in ()).throw(RuntimeError('duplicate grading'))) if prior else ask_factory(dsn,user,request,trace,model)
                result=grade_submission(dsn,answer_id=aid,user_id=user,model_id=model['id'],request_id=request,
                    prompt_version='essay-v2',ask=ask,exam_active=exam_active)
            if result['status']!='ok':
                raise EssayError(409 if result['status']=='blocked' else 503,'GRADE_'+result['status'].upper(),
                     result.get('reason') or '자동 채점을 완료하지 못했습니다. 동일 답안으로 다시 시도할 수 있습니다.')
            rules={r['code']:r for r in issued['snapshot']['rubric']}
            result['answer_id']=str(aid)
            result['model_answer']=issued['snapshot'].get('model_answer','')
            for r in result['criteria']:
                rule=rules[r['code']]
                r.update(name=rule['description'],accepted=rule.get('accepted'),not_accepted=rule.get('not_accepted'))
            return result
        finally:
            lock.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))",('essay:'+str(issued_id),))
