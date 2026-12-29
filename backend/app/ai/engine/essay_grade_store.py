"""Backend-only bridge: load trusted submitted answer -> Sol graph -> CALL PostgreSQL.
No DB transaction is held across AI inference. All identities are authenticated server values.
"""
import psycopg
from psycopg.types.json import Jsonb
from .grading_graph import build

def grade_submission(dsn, *, answer_id, user_id, model_id, request_id, prompt_version, ask, exam_active, quality_check=True):
    if exam_active():
        return {'status':'blocked','rule':'exam'}
    with psycopg.connect(dsn) as db:
        row=db.execute("""SELECT q.snapshot,a.response FROM answers a
          JOIN exam_questions q ON q.id=a.exam_question_id
          LEFT JOIN exam_sessions x ON x.id=q.exam_session_id
          WHERE a.id=%s AND q.user_id=%s AND a.submitted_at IS NOT NULL
          AND jsonb_typeof(a.response)='string' AND q.snapshot->>'kind'='essay'
          AND (q.exam_session_id IS NULL OR (x.ended_at IS NOT NULL AND x.status<>'open'))""",
          (answer_id,user_id)).fetchone()
        if not row:
            raise PermissionError('No authorized submitted essay')
        snapshot,answer=row
        prior=db.execute("SELECT id FROM evaluations WHERE answer_id=%s AND stage='initial'",(answer_id,)).fetchone()
    if prior:
        # The procedure itself returns the existing grade, with ownership checked again.
        grade={}
    else:
        if not isinstance(snapshot.get('rubric'),list) or not snapshot['rubric']:
            raise ValueError('Missing issue-time rubric')
        grade=build(ask=ask,exam_active=exam_active,quality_check=quality_check).invoke({'submission':{
            'stem':snapshot['stem'],'rubric':snapshot['rubric'],
            'model_answer':snapshot.get('model_answer') or '', 'answer':answer}})['result']
        if grade['status']!='ok':
            return grade
    if exam_active():
        return {'status':'blocked','rule':'exam'}
    with psycopg.connect(dsn) as db:
        db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",('exam:'+str(user_id),))
        # Serialize final persistence against the existing exam start operation.
        if exam_active():return {'status':'blocked','rule':'exam'}
        saved=db.execute("CALL save_essay_grade(%s,%s,%s,%s,%s,%s,NULL::jsonb)",
            (answer_id,user_id,model_id,request_id,prompt_version,Jsonb(grade))).fetchone()[0]
    return saved
