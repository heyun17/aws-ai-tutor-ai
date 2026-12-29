"""PostgreSQL repository for grade HITL only. Authenticated instructor identity from FastAPI."""
import json
from decimal import Decimal, InvalidOperation
from contextlib import asynccontextmanager
from uuid import UUID,uuid4
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from .workflow import guard,Blocked
from .grade_correction_mcp import call_correction
from .grade_review_mcp import call_review
from .grade_review_rag import retrieve_review
from .retrieval import embed

_SCOPE="""SELECT p.id,p.decision,p.corrected_score,p.reason,p.applied_at,p.thread_id,p.review_status,p.review_reason,
  a.id AS answer_id,q.max_score,q.snapshot,a.response,q.exam_session_id,original.id AS question_id,p.course_id
  FROM approvals p JOIN appeals ap ON ap.id=p.appeal_id AND ap.course_id=p.course_id
  JOIN answers a ON a.id=ap.answer_id JOIN exam_questions q ON q.id=a.exam_question_id AND q.user_id=ap.user_id
  JOIN questions original ON original.id=q.question_id AND original.course_id=p.course_id
  JOIN course_instructors ci ON ci.course_id=p.course_id AND ci.instructor_id=p.instructor_id
  JOIN users u ON u.id=ci.instructor_id AND u.is_active
  JOIN roles r ON r.id=u.role_id AND r.name='instructor'
  LEFT JOIN exam_sessions x ON x.id=q.exam_session_id
  WHERE p.id=%s AND p.instructor_id=%s AND p.thread_id=%s
  AND q.snapshot->>'kind'='essay' AND a.submitted_at IS NOT NULL AND jsonb_typeof(a.response)='string'
  AND (q.exam_session_id IS NULL OR (x.ended_at IS NOT NULL AND x.status<>'open'))"""

class GradeReviewStore:
    def __init__(self,dsn,*,approval_id,instructor_id,thread_id,model_id,prompt_version,request_id=None,trace_id=None,mcp_call=call_correction,review_call=call_review,embed_query=embed):
        self.dsn=dsn;self.approval_id=UUID(str(approval_id));self.instructor_id=UUID(str(instructor_id));self.thread_id=UUID(str(thread_id))
        self.model_id=UUID(str(model_id)) if model_id is not None else None;self.prompt_version=prompt_version;self.request_id=UUID(str(request_id or uuid4()));self.trace_id=UUID(str(trace_id or uuid4()));self.mcp_call=mcp_call;self.review_call=review_call;self.embed_query=embed_query
    def connect(self):return psycopg.connect(self.dsn,row_factory=dict_row)
    def _scope(self,db,approval_id,lock=False):
        if UUID(str(approval_id))!=self.approval_id:raise PermissionError('Wrong approval scope')
        row=db.execute(_SCOPE+(' FOR UPDATE OF p,a' if lock else ''),
          (self.approval_id,self.instructor_id,self.thread_id)).fetchone()
        if not row:raise PermissionError('Not the assigned instructor')
        return row
    def authorize_start(self,approval_id,thread_id):
        if UUID(str(thread_id))!=self.thread_id:return False
        with self.connect() as db:
            self._scope(db,approval_id)
            return True
    def _decision(self,row,value):
        d=value.get('decision'); reason=value.get('reason')
        if d not in ('correct','maintain') or not isinstance(reason,str) or not reason.strip() or len(reason)>2000:raise ValueError('Invalid decision')
        reason=guard(reason,exam_active=lambda:False)
        score=None
        if d=='correct':
            try:score=Decimal(str(value.get('corrected_score')))
            except (InvalidOperation,ValueError):raise ValueError('Invalid score')
            if not score.is_finite() or not 0<=score<=row['max_score']:raise ValueError('Score outside rubric')
            if score==0:score=Decimal(0)
        elif value.get('corrected_score') is not None:raise ValueError('Maintain cannot change score')
        if row['decision'] is not None and (row['decision'],row['reason'],row['corrected_score'])!=(d,reason,score):
            raise PermissionError('Different decision already accepted')
        return dict(decision=d,reason=reason,corrected_score=None if score is None else (format(score,'f').rstrip('0').rstrip('.') if '.' in format(score,'f') else format(score,'f')))
    def authorize_resume(self,approval_id,thread_id,decision):
        if not self.authorize_start(approval_id,thread_id):raise PermissionError('Wrong thread')
        with self.connect() as db:return self._decision(self._scope(db,approval_id),decision)
    def review_data(self,approval_id,kind):
        if kind!='grade':raise ValueError('Wrong review kind')
        # Authorize scope locally, then obtain the actual answer and initial grade via MCP.
        with self.connect() as db:
            row=self._scope(db,approval_id)
        data=self.review_call(self.dsn,approval_id=self.approval_id,instructor_id=self.instructor_id,
                              thread_id=self.thread_id)
        try:
            with self.connect() as db:
                row=self._scope(db,approval_id)
                data['sources']=retrieve_review(db,question_id=row['question_id'],course_id=row['course_id'],
                        request_id=self.request_id,stem=data['stem'],rubric=data['rubric'],embed_query=self.embed_query)
        except (PermissionError,ValueError,Blocked):
            raise
        except Exception:
            raise ConnectionError('Essay recheck retrieval unavailable') from None
        return data
    def existing_assessment(self,approval_id):
        with self.connect() as db:
            row=self._scope(db,approval_id)
            if row['review_status']=='deferred':
                return {'model':'gpt-6.2-sol','status':'defer','reason':row['review_reason']}
            if row['review_status']=='ready':
                prior=db.execute("SELECT * FROM evaluations WHERE approval_id=%s AND stage='recheck'",(self.approval_id,)).fetchone()
                if prior:
                    ds=db.execute("SELECT criterion_code AS code,points::text,score::text,evidence FROM evaluation_details WHERE evaluation_id=%s ORDER BY criterion_code",(prior['id'],)).fetchall()
                    return dict(model='gpt-6.2-sol',score=str(prior['score']),max_score=str(prior['max_score']),reason=prior['reason'],criteria=ds)
        return None
    def record_assessment(self,approval_id,result):
        with self.connect() as db:
            row=self._scope(db,approval_id,True)
            prior=db.execute("SELECT * FROM evaluations WHERE approval_id=%s AND stage='recheck'",(self.approval_id,)).fetchone()
            if not prior and result.get('status')=='defer':
                db.execute("UPDATE approvals SET review_status='deferred',review_reason=%s WHERE id=%s",(result['reason'],self.approval_id))
                return result
            if not prior:
                guard(json.dumps(result,ensure_ascii=False),exam_active=lambda:False,output=True)
                if not db.execute("SELECT 1 FROM models WHERE id=%s AND active AND (model_id='gpt-6.2-sol' OR alias='gpt-6.2-sol')",(self.model_id,)).fetchone():
                    raise ValueError('Invalid Sol model')
                rules={r['code']:Decimal(str(r['points'])) for r in row['snapshot']['rubric']}
                details=result['criteria']
                if (len(details)!=len(rules) or {r['code'] for r in details}!=set(rules)
                   or any(Decimal(r['points'])!=rules[r['code']] or not 0<=Decimal(r['score'])<=rules[r['code']] for r in details)
                   or sum(rules.values())!=row['max_score'] or Decimal(result['max_score'])!=row['max_score']
                   or sum(Decimal(r['score']) for r in details)!=Decimal(result['score'])):
                    raise ValueError('Recheck rubric mismatch')
                prior=db.execute("""INSERT INTO evaluations(answer_id,stage,approval_id,score,max_score,reason,model_id,prompt_version,request_id,is_current)
                    VALUES(%s,'recheck',%s,%s,%s,%s,%s,%s,%s,false) RETURNING *""",
                    (row['answer_id'],self.approval_id,Decimal(result['score']),row['max_score'],result['reason'],self.model_id,self.prompt_version,self.request_id)).fetchone()
                for d in details:db.execute("INSERT INTO evaluation_details(evaluation_id,criterion_code,points,score,evidence) VALUES(%s,%s,%s,%s,%s)",
                    (prior['id'],d['code'],Decimal(d['points']),Decimal(d['score']),d['evidence']))
            db.execute("UPDATE approvals SET review_status='ready',review_reason=%s WHERE id=%s",(prior['reason'],self.approval_id))
            ds=db.execute("SELECT criterion_code AS code,points::text,score::text,evidence FROM evaluation_details WHERE evaluation_id=%s ORDER BY criterion_code",(prior['id'],)).fetchall()
            return dict(model='gpt-6.2-sol',score=str(prior['score']),max_score=str(prior['max_score']),reason=prior['reason'],criteria=ds)
    def _final(self,db,row):
        if row['decision']=='correct':
            e=db.execute("SELECT id,score,max_score,reason FROM evaluations WHERE approval_id=%s AND stage='final'",(self.approval_id,)).fetchone()
            if e is None:raise RuntimeError('Missing applied evaluation')
            return dict(decision='correct',approval_id=str(self.approval_id),evaluation_id=str(e['id']),score=str(e['score']),max_score=str(e['max_score']),reason=e['reason'])
        # Stable replay of maintained score, even if another future approval changes it.
        audit=db.execute("SELECT entity_id,changes FROM audit_logs WHERE approval_id=%s AND action='grade.maintain'",(self.approval_id,)).fetchone()
        if audit is None:raise RuntimeError('Missing maintain audit')
        return dict(decision='maintain',approval_id=str(self.approval_id),evaluation_id=str(audit['entity_id']),score=str(audit['changes']['score']),max_score=str(row['max_score']),reason=row['reason'])
    def apply_decision(self,approval_id,kind,decision):
        if kind!='grade':raise ValueError('Wrong review kind')
        with self.connect() as db:
            row=self._scope(db,approval_id,True)
            d=self._decision(row,decision)
            if row['applied_at'] is not None:return self._final(db,row)
            old=db.execute("SELECT id,score FROM evaluations WHERE answer_id=%s AND is_current",(row['answer_id'],)).fetchone()
            if old is None:raise ValueError('No current grade')
            if row['decision'] is None:
                db.execute("UPDATE approvals SET decision=%s,reason=%s,corrected_score=%s,decided_at=now() WHERE id=%s",
                    (d['decision'],d['reason'],d['corrected_score'],self.approval_id))
            if d['decision']=='maintain':
                db.execute("""INSERT INTO audit_logs(request_id,trace_id,user_id,thread_id,exam_session_id,approval_id,action,entity_type,entity_id,changes)
                    VALUES(%s,%s,%s,%s,%s,%s,'grade.maintain','evaluation',%s,%s)""",
                    (self.request_id,str(self.trace_id),self.instructor_id,self.thread_id,row['exam_session_id'],self.approval_id,old['id'],Jsonb({'score':str(old['score'])})))
                db.execute('UPDATE approvals SET applied_at=now() WHERE id=%s',(self.approval_id,))
                return self._final(db,self._scope(db,approval_id))
        # Recorded decision committed before MCP; crash/retry can resume the same approval.
        return self.mcp_call(self.dsn,approval_id=self.approval_id,instructor_id=self.instructor_id,
          thread_id=self.thread_id,request_id=self.request_id,trace_id=self.trace_id)

@asynccontextmanager
async def approval_lock(store):
    """Serialize start/resume across pods; no row/transaction locked across MCP or AI."""
    async with await psycopg.AsyncConnection.connect(store.dsn,autocommit=True) as db:
        await db.execute("SELECT pg_advisory_lock(hashtextextended(%s,0))",('grade:'+str(store.approval_id),))
        try:yield
        finally:await db.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))",('grade:'+str(store.approval_id),))
