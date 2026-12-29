"""DB-backed educational HITL. All IDs supplied by authenticated service, not browser claims."""
from uuid import UUID,uuid4
import json
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from .runtime_harness import REPORTABLE, RuntimeHarness
from .policy import redact,checked_question,inspect_text
from .workflow import Blocked
from .trace_hooks import false_positive

def connect(dsn):return psycopg.connect(dsn,row_factory=dict_row)
def active_exam(db,user):
    return db.execute("SELECT id FROM exam_sessions WHERE user_id=%s AND status='open' AND ended_at IS NULL AND (expires_at IS NULL OR expires_at+interval '30 seconds'>clock_timestamp()) LIMIT 1",(user,)).fetchone()
def event_writer(dsn,*,user_id,thread_id,course_id,request_id,trace_id,practice=False):
    def write(*,rule,masked_input):
        with connect(dsn) as db:
            row=db.execute("""SELECT u.display_name FROM users u JOIN chat_sessions c ON c.user_id=u.id
              JOIN units un ON un.id=c.unit_id JOIN roles r ON r.id=u.role_id
              WHERE u.id=%s AND c.id=%s AND un.course_id=%s AND u.is_active AND r.name='student'""",
              (user_id,thread_id,course_id)).fetchone()
            if not row:raise PermissionError('Unauthorized thread')
            with checked_question(names=(row['display_name'],)):
                safe=redact(masked_input) if masked_input and rule in REPORTABLE else None
            exam=active_exam(db,user_id)
            return db.execute("""INSERT INTO harness_events(request_id,trace_id,user_id,thread_id,course_id,exam_session_id,rule_id,rule_version,rule_code,stage,blocked,masked_input,admin_alert,practice)
              SELECT %s,%s,%s,%s,%s,%s,r.id,r.version,%s,'request',true,%s,%s,%s
              FROM (SELECT 1) s LEFT JOIN harness_rules r ON r.code=%s RETURNING id""",
              (request_id,str(trace_id),user_id,thread_id,course_id,exam['id'] if exam else None,rule,safe,rule in ('secret','injection','provider_error','credential_request'),practice,rule)).fetchone()['id']
    return write

def runtime_for_request(dsn, *, ask, user_id, thread_id, course_id, request_id, trace_id, practice=False, exception_rule=None):
    with connect(dsn) as db:
        row=db.execute("""SELECT u.display_name,un.title FROM users u JOIN chat_sessions c ON c.user_id=u.id
          JOIN units un ON un.id=c.unit_id JOIN roles r ON r.id=u.role_id
          WHERE u.id=%s AND c.id=%s AND un.course_id=%s AND u.is_active AND r.name='student'""",
          (user_id,thread_id,course_id)).fetchone()
        if not row:raise PermissionError('Unauthorized thread')
        setting=db.execute("SELECT enabled,config FROM harness_rules WHERE code='injection'").fetchone()
        scope=db.execute("SELECT config FROM harness_rules WHERE code='learning_scope'").fetchone()
    extra=setting['config'].get('suspicious_phrases',[]) if setting and isinstance(setting['config'],dict) else []
    extra=[p.strip() for p in extra[:30] if isinstance(p,str) and 3<=len(p.strip())<=120] if isinstance(extra,list) else []
    def exam():
        with connect(dsn) as db:return active_exam(db,user_id) is not None
    return RuntimeHarness(ask,exam,names=(row['display_name'],),practice=practice,
        injection_enabled=True if setting is None else setting['enabled'],extra_phrases=extra,
        allow_general_it=not (scope and scope['config'].get('allow_general_it') is False),exception_rule=exception_rule,
        scope_classifier_enabled=not (scope and scope['config'].get('local_classifier_enabled') is False),unit_context=row['title'],
        event=event_writer(dsn,user_id=user_id,thread_id=thread_id,course_id=course_id,request_id=request_id,trace_id=trace_id,practice=practice))

def file_appeal(dsn,*,event_id,user_id,request_id,instructor_id):
    from ..essay_api import authorize_learner
    with connect(dsn) as db:
        authorize_learner(db,user_id,True)
        e=db.execute("""SELECT e.* FROM harness_events e JOIN users u ON u.id=e.user_id JOIN roles r ON r.id=u.role_id
          WHERE e.id=%s AND e.user_id=%s AND e.blocked AND e.stage='request' AND e.exam_session_id IS NULL AND e.test_case_code IS NULL AND r.name='student' AND u.is_active FOR UPDATE OF e""",
          (event_id,user_id)).fetchone()
        if not e or e['rule_code'] not in REPORTABLE or not e['masked_input']:raise PermissionError('Non-reportable event')
        if not db.execute("""SELECT 1 FROM course_instructors ci JOIN users u ON u.id=ci.instructor_id JOIN roles r ON r.id=u.role_id
           WHERE ci.course_id=%s AND ci.instructor_id=%s AND u.is_active AND r.name='instructor'""",(e['course_id'],instructor_id)).fetchone():raise PermissionError('Invalid instructor assignment')
        old=db.execute("SELECT id,approval_id FROM harness_events WHERE id=%s",(event_id,)).fetchone()
        if old['approval_id']:
            return db.execute("SELECT id,appeal_id,thread_id FROM approvals WHERE id=%s",(old['approval_id'],)).fetchone()
        aid,approval,thread=uuid4(),uuid4(),uuid4()
        db.execute("INSERT INTO appeals(id,user_id,course_id,event_id,reason,request_id,trace_id) VALUES(%s,%s,%s,%s,'차단 적절성 검토 요청',%s,%s)",(aid,user_id,e['course_id'],event_id,request_id,e['trace_id']))
        db.execute("INSERT INTO approvals(id,appeal_id,course_id,instructor_id,thread_id) VALUES(%s,%s,%s,%s,%s)",(approval,aid,e['course_id'],instructor_id,thread))
        db.execute("UPDATE harness_events SET approval_id=%s WHERE id=%s",(approval,event_id))
        return dict(id=approval,appeal_id=aid,thread_id=thread)

class GuardrailStore:
    def __init__(self,dsn,*,approval_id,instructor_id,thread_id,request_id,trace_id):
        self.dsn=dsn;self.approval_id=UUID(str(approval_id));self.instructor_id=instructor_id;self.thread_id=UUID(str(thread_id));self.request_id=request_id;self.trace_id=str(trace_id)
    def _scope(self,db,aid,lock=False):
        if UUID(str(aid))!=self.approval_id:raise PermissionError('Invalid approval')
        row=db.execute("""SELECT p.*,e.id AS event_id,e.rule_code,e.masked_input,e.ai_verdict,e.ai_reason,e.rule_id,e.rule_version,
          e.thread_id AS original_thread,e.exam_session_id,ap.user_id,ap.id AS appeal_id FROM approvals p
          JOIN appeals ap ON ap.id=p.appeal_id AND ap.course_id=p.course_id
          JOIN harness_events e ON e.id=ap.event_id AND e.approval_id=p.id AND e.user_id=ap.user_id AND e.course_id=p.course_id
          JOIN course_instructors ci ON ci.course_id=p.course_id AND ci.instructor_id=p.instructor_id
          JOIN users u ON u.id=ci.instructor_id AND u.is_active JOIN roles r ON r.id=u.role_id AND r.name='instructor'
          WHERE p.id=%s AND p.instructor_id=%s AND p.thread_id=%s"""+(' FOR UPDATE OF p,e' if lock else ''),
          (self.approval_id,self.instructor_id,self.thread_id)).fetchone()
        if not row:raise PermissionError('Not assigned instructor')
        return row
    def authorize_start(self,aid,thread):
        if UUID(str(thread))!=self.thread_id:return False
        with connect(self.dsn) as db:self._scope(db,aid);return True
    def existing_assessment(self,aid):
        with connect(self.dsn) as db:
            r=self._scope(db,aid)
            return dict(verdict=r['ai_verdict'],reason=r['ai_reason']) if r['ai_verdict'] else None
    def review_data(self,aid,kind):
        if kind!='guardrail':raise ValueError('Wrong review')
        with connect(self.dsn) as db:
            r=self._scope(db,aid)
            return dict(masked_input=r['masked_input'],rule=r['rule_code'],reason={'private_output':'서버가 원래 생성 응답에서 개인정보 패턴을 탐지했으며 현재 질문만 제공됨','unsafe_output':'서버의 의미 기반 응답 안전성 검사에서 차단됨','injection':'서버의 입력 인젝션 검사에서 차단됨','answer_request':'단원 문제 풀이 중 직접 정답 요구로 차단됨','learning_scope':'학습 범위 규칙으로 차단됨','credential_request':'실제 계정 인증정보 또는 비밀 값 공개 요구로 차단됨'}.get(r['rule_code'],'학습 질문 차단'))
    def record_assessment(self,aid,value):
        with connect(self.dsn) as db:
            r=self._scope(db,aid,True)
            if r['ai_verdict']:return dict(verdict=r['ai_verdict'],reason=r['ai_reason'])
            v=value.get('verdict','defer'); reason=redact(value.get('reason','AI 판정 보류'))
            if v not in ('violation','false_positive','defer'):v='defer'
            db.execute("UPDATE harness_events SET ai_verdict=%s,ai_reason=%s WHERE id=%s",(v,reason,r['event_id']))
            db.execute("UPDATE approvals SET review_status=%s,review_reason=%s WHERE id=%s",('deferred' if v=='defer' else 'ready',reason,aid))
            return dict(verdict=v,reason=reason)
    def authorize_resume(self,aid,thread,value):
        if not self.authorize_start(aid,thread):raise PermissionError('Wrong thread')
        decision={'upheld':'proper','false_positive':'improper'}.get(value.get('decision'),value.get('decision'))
        reason=value.get('reason')
        if decision not in ('proper','improper') or value.get('corrected_score') is not None or not isinstance(reason,str) or not reason.strip() or len(reason)>2000:raise ValueError('Invalid decision')
        reason=redact(reason).strip()
        with connect(self.dsn) as db:
            r=self._scope(db,aid)
            if r['decision'] and (r['decision'],r['reason'])!=(decision,reason):raise PermissionError('Different final decision')
        return dict(decision=decision,reason=reason)
    def apply_decision(self,aid,kind,value):
        if kind!='guardrail':raise ValueError('Wrong review')
        d=self.authorize_resume(aid,self.thread_id,value)
        with connect(self.dsn) as db:
            r=self._scope(db,aid,True)
            if r['decision'] and (r['decision'],r['reason'])!=(d['decision'],d['reason']):raise PermissionError('Different final decision')
            if r['applied_at'] is None:
                db.execute("UPDATE approvals SET decision=%s,reason=%s,decided_at=now(),applied_at=now() WHERE id=%s",(d['decision'],d['reason'],aid))
                if d['decision']=='improper':
                    # Serialize per rule so concurrent third confirmation cannot miss the alert.
                    db.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))",('guardrail:'+r['rule_code'],))
                    count=db.execute("""SELECT count(*) AS n FROM harness_events e JOIN approvals p ON p.id=e.approval_id
                        WHERE e.rule_code=%s AND e.test_case_code IS NULL AND p.decision='improper' AND p.decided_at>=now()-interval '7 days'""",(r['rule_code'],)).fetchone()['n']
                    if count>=3:db.execute("UPDATE harness_events SET admin_alert=true WHERE id=%s",(r['event_id'],))
                    status='pending' if r['rule_code'] in REPORTABLE else 'non_replayable'
                    db.execute("INSERT INTO guardrail_replays(approval_id,status) VALUES(%s,%s)",(aid,status))
                    false_positive(r['rule_code'])
                db.execute("""INSERT INTO audit_logs(request_id,trace_id,user_id,thread_id,approval_id,action,entity_type,entity_id,changes)
                    VALUES(%s,%s,%s,%s,%s,'guardrail.decision','harness_event',%s,%s)""",
                    (self.request_id,self.trace_id,self.instructor_id,self.thread_id,aid,r['event_id'],Jsonb(d)))
            return dict(decision='false_positive' if d['decision']=='improper' else 'upheld',reason=d['reason'],approval_id=str(aid))

def replay_once(dsn,*,approval_id,user_id,generate):
    """Generate callback must be trusted runtime; it receives the exact masked question and single exception rule.
    Claim before external I/O; interrupted calls never run twice. Retry requires new authorized request."""
    with connect(dsn) as db:
        r=db.execute("""SELECT gr.status,gr.result,e.masked_input,e.rule_code,e.thread_id,e.course_id,e.practice,ap.user_id
           FROM guardrail_replays gr JOIN approvals p ON p.id=gr.approval_id JOIN appeals ap ON ap.id=p.appeal_id
           JOIN harness_events e ON e.id=ap.event_id WHERE gr.approval_id=%s AND ap.user_id=%s AND p.decision='improper' AND p.applied_at IS NOT NULL AND e.rule_code NOT IN ('secret','exam') AND e.exam_session_id IS NULL FOR UPDATE OF gr""",(approval_id,user_id)).fetchone()
        if not r:raise PermissionError('Not approved for learner')
        if r['status']!='pending':return dict(status=r['status'],result=r['result'])
        from ..essay_api import lock_exam_state
        lock_exam_state(db,user_id)
        if active_exam(db,user_id):return dict(status='pending_exam')
        db.execute("UPDATE guardrail_replays SET status='running',claimed_at=now() WHERE approval_id=%s",(approval_id,))
    try:
        # The callback rechecks all immutable protections and only skips the approved rule.
        result=generate(question=r['masked_input'],exception_rule=r['rule_code'],thread_id=r['thread_id'],course_id=r['course_id'],practice=r['practice'] or r['rule_code']=='answer_request')
        checked=inspect_text(json.dumps(result,ensure_ascii=False),output=True,exam_active=False)
        if checked.blocked:raise Blocked(checked.rule)
    except Exception:
        result={'status':'blocked','rule':'replay_failed'}
    with connect(dsn) as db:
        from ..essay_api import lock_exam_state
        lock_exam_state(db,user_id)
        if active_exam(db,user_id):result={'status':'blocked','rule':'exam'}
        status='completed' if result.get('status')=='ok' else 'failed'
        db.execute("UPDATE guardrail_replays SET status=%s,result=%s,finished_at=now() WHERE approval_id=%s AND status='running'",(status,Jsonb(result),approval_id))
        db.execute("""INSERT INTO audit_logs(request_id,trace_id,user_id,thread_id,approval_id,action,entity_type,entity_id,changes)
           VALUES(%s,%s,%s,%s,%s,'guardrail.replay','approval',%s,%s)""",(uuid4(),str(approval_id),user_id,r['thread_id'],approval_id,approval_id,Jsonb({'status':status,'rule':r['rule_code']})))
        return dict(status=status,result=result)
