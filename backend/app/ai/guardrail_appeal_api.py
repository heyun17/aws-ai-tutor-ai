"""Guardrail reports and approval-bound, single-use replay; no policy mutation."""
import asyncio
from uuid import uuid4
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from .essay_api import connect,authorize_learner,EssayError,provider
from .appeal_api import pick_instructor,reason_text
from .engine.guardrail_store import GuardrailStore,file_appeal,replay_once
from .engine.grade_review_store import approval_lock
from .engine.runtime_harness import REPORTABLE
from .engine.hitl import build,start,resume
from .engine.trace_hooks import trace_context
from .tutor_api import chat_turn

_ROW="""SELECT p.id AS approval_id,p.instructor_id,p.thread_id,p.decision,p.reason,p.applied_at,
    p.review_status,ap.id AS appeal_id,ap.user_id,ap.course_id,ap.created_at,e.id AS event_id,
    e.rule_code,e.masked_input,e.ai_verdict,e.ai_reason,e.practice,e.exam_session_id,
    gr.status AS replay_status,gr.result AS replay_result
    FROM appeals ap JOIN approvals p ON p.appeal_id=ap.id AND p.course_id=ap.course_id
    JOIN harness_events e ON e.id=ap.event_id AND e.approval_id=p.id AND e.user_id=ap.user_id AND e.course_id=ap.course_id
    LEFT JOIN guardrail_replays gr ON gr.approval_id=p.id
    WHERE ap.event_id IS NOT NULL"""
_AUTH=""" AND EXISTS(SELECT 1 FROM course_instructors ci JOIN users u ON u.id=ci.instructor_id
    JOIN roles r ON r.id=u.role_id WHERE ci.course_id=p.course_id AND ci.instructor_id=p.instructor_id
    AND u.is_active AND r.name='instructor')"""

def _learner_row(dsn,user,appeal):
    with connect(dsn) as db:
        authorize_learner(db,user,True)
        row=db.execute(_ROW+" AND ap.id=%s AND ap.user_id=%s",(appeal,user)).fetchone()
        if not row:raise EssayError(404,"APPEAL_NOT_FOUND","신고 내역을 찾을 수 없습니다.")
        return row

def _teacher_row(dsn,teacher,approval):
    with connect(dsn) as db:
        row=db.execute(_ROW+" AND p.id=%s AND p.instructor_id=%s"+_AUTH,(approval,teacher)).fetchone()
        if not row:raise EssayError(404,"APPROVAL_NOT_FOUND","배정된 승인 건을 찾을 수 없습니다.")
        return row

def _student_view(row):
    out=dict(id=str(row["appeal_id"]),appeal_id=str(row["appeal_id"]),kind="guardrail",
             status="waiting_instructor" if not row["applied_at"] else "resolved",
             replay_status=row["replay_status"])
    if row["applied_at"] and row["replay_status"] in ("pending","running"):
        out["status"]="waiting_replay"
    elif row["applied_at"]:
        out.update(decision="false_positive" if row["decision"]=="improper" else "upheld",reason=row["reason"])
        if row["replay_status"]=="completed" and row["replay_result"]:
            out["answer"]=row["replay_result"].get("answer","")
    return out

def list_guardrails(dsn,teacher):
    with connect(dsn) as db:
        rows=db.execute(_ROW+" AND p.instructor_id=%s AND p.applied_at IS NULL"+_AUTH+
                        " ORDER BY ap.created_at,p.id LIMIT 100",(teacher,)).fetchall()
    return [dict(id=str(r["approval_id"]),kind="guardrail",appeal_id=str(r["appeal_id"]),
        title="AI 튜터 차단 신고",created_at=r["created_at"].isoformat(),message=r["masked_input"],
        context="단원 문제 풀이 중" if r["practice"] else "학습 중",
        rule_id=r["rule_code"],ai_label=r["ai_verdict"],ai_reason=r["ai_reason"],
        review_status=r["review_status"]) for r in rows]

def review(dsn,row,request,trace,decision=None):
    store=GuardrailStore(dsn,approval_id=row["approval_id"],instructor_id=row["instructor_id"],
                         thread_id=row["thread_id"],request_id=request,trace_id=trace)
    with connect(dsn) as db:
        models=db.execute("""SELECT id,input_per_million,output_per_million FROM models WHERE active
                  AND (model_id='gpt-6.2-sol' OR alias='gpt-6.2-sol')""").fetchall()
    adapter=None
    def authorize():
        if not store.authorize_start(store.approval_id,store.thread_id):raise PermissionError("Invalid scope")
    def ask(*args):
        nonlocal adapter
        if len(models)!=1:raise ConnectionError("Sol not configured")
        try:
            if adapter is None:
                adapter=provider(dsn,row["user_id"],request,trace,models[0],feature="guardrail_review",
                    authorize=authorize,approval_id=store.approval_id,thread_id=store.thread_id,prompt_version="guardrail-review-v2")
            return adapter(*args)
        except EssayError:raise ConnectionError("Classification unavailable") from None
    async def execute():
        async with approval_lock(store):
            async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
                graph=build(saver=saver,repository=store,ask=ask,kind="guardrail")
                with trace_context(request_id=request,trace_id=trace,thread_id=store.thread_id,user_id=row["user_id"],approval_id=store.approval_id):
                    if decision is not None:store.authorize_resume(store.approval_id,store.thread_id,decision)
                    await start(graph,approval_id=store.approval_id,thread_id=store.thread_id,authorize_start=store.authorize_start)
                    if decision is not None:
                        return await resume(graph,approval_id=store.approval_id,thread_id=store.thread_id,
                                            decision=decision,authorize_resume=store.authorize_resume)
    return asyncio.run(execute())

def submit_report(dsn,user,trace,thread,request):
    with connect(dsn) as db:
        authorize_learner(db,user,True)
        events=db.execute("""SELECT e.id,e.course_id,e.rule_code,e.masked_input,e.approval_id
            FROM harness_events e JOIN chat_sessions c ON c.id=e.thread_id AND c.user_id=e.user_id
            JOIN units u ON u.id=c.unit_id AND u.course_id=e.course_id
            WHERE e.user_id=%s AND e.thread_id=%s AND e.trace_id=%s AND e.stage='request' AND e.blocked
            AND e.exam_session_id IS NULL AND e.test_case_code IS NULL""",(user,thread,str(trace))).fetchall()
        if len(events)!=1:raise EssayError(404,"EVENT_NOT_FOUND","신고할 차단 기록을 찾을 수 없습니다.")
        e=events[0]
        if e["rule_code"] not in REPORTABLE or not e["masked_input"]:
            raise EssayError(400,"NOT_REPORTABLE","이 차단은 신고로 해제할 수 없습니다.")
        if e["approval_id"]:
            prior=db.execute("SELECT instructor_id FROM approvals WHERE id=%s",(e["approval_id"],)).fetchone()
            teacher=prior["instructor_id"]
        else:teacher=pick_instructor(db,e["course_id"])
    try:
        a=file_appeal(dsn,event_id=e["id"],user_id=user,request_id=request,instructor_id=teacher)
    except PermissionError:raise EssayError(403,"REPORT_FORBIDDEN","신고 권한을 확인할 수 없습니다.") from None
    row=_learner_row(dsn,user,a["appeal_id"])
    if not row["applied_at"]:review(dsn,row,request,uuid4())
    return _student_view(_learner_row(dsn,user,a["appeal_id"]))

def _replay(dsn,row):
    def generate(*,question,exception_rule,thread_id,course_id,practice):
        # Same metered tutor graph and fresh policy checks. No new chat message, no mutation
        # of the learner's current lesson/quiz checkpoint. Only this exact report is replayed.
        return chat_turn(dsn,row["user_id"],unit=None,thread=thread_id,message=question,
            mode="exam" if practice else "learn",action="chat",quiz_id=None,choice=None,
            request=uuid4(),trace=uuid4(),replay=True,exception_rule=exception_rule)
    if row["decision"]=="improper" and row["replay_status"]=="pending":
        return replay_once(dsn,approval_id=row["approval_id"],user_id=row["user_id"],generate=generate)

def status(dsn,user,appeal):
    row=_learner_row(dsn,user,appeal)
    # Existing student UI only exposes a result-check GET. Pending approved replay is claimed
    # once here if the decision happened during an exam; repeated GETs do not call the AI again.
    if row["applied_at"]:_replay(dsn,row)
    return _student_view(_learner_row(dsn,user,appeal))

def decide(dsn,teacher,approval,decision,reason,score,request,trace):
    row=_teacher_row(dsn,teacher,approval)
    if decision not in ("upheld","false_positive") or score is not None:
        raise EssayError(400,"INVALID_DECISION","차단 신고 결정과 사유를 확인해 주세요.")
    with connect(dsn) as db:
        name=db.execute("SELECT display_name FROM users WHERE id=%s",(teacher,)).fetchone()["display_name"]
    try:
        result=review(dsn,row,request,trace,dict(decision=decision,reason=reason_text(reason,name)))
    except ValueError:raise EssayError(400,"INVALID_DECISION","결정 사유를 확인해 주세요.") from None
    except PermissionError:raise EssayError(409,"DECISION_CONFLICT","이미 다른 결정이 접수되었습니다.") from None
    if not result:raise EssayError(503,"REVIEW_UNAVAILABLE","승인 처리를 완료하지 못했습니다.")
    # Defer replay until student checks result. This does not hold the instructor request open
    # for a second model workflow (and can never initiate during an active mock exam).
    return {"status":"resolved",**result}
