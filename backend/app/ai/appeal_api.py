"""Grade appeal HTTP adapter. Instructor and course scope are determined by the DB."""
import asyncio
from uuid import uuid4
from decimal import Decimal
from .essay_api import connect,authorize_learner,EssayError,provider
from .engine.policy import checked_question,redact,has_secret
from .engine.guards import Blocked
from .engine.grade_review_store import GradeReviewStore,approval_lock
from .engine.hitl import build,start,resume
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from .engine.trace_hooks import trace_context
from .engine.retrieval import embed

_GRADE_ROW="""SELECT p.id AS approval_id,p.thread_id,p.instructor_id,p.review_status,p.review_reason,
    p.decision,p.reason AS decision_reason,p.corrected_score,p.applied_at,ap.id AS appeal_id,
    ap.user_id,ap.course_id,ap.answer_id,ap.reason AS appeal_reason,ap.created_at,
    q.snapshot,q.max_score,a.response,i.score AS initial_score,
    e.score AS current_score,rv.score AS suggested_score
    FROM appeals ap JOIN approvals p ON p.appeal_id=ap.id AND p.course_id=ap.course_id
    JOIN answers a ON a.id=ap.answer_id
    JOIN exam_questions q ON q.id=a.exam_question_id AND q.user_id=ap.user_id
    JOIN evaluations i ON i.answer_id=a.id AND i.stage='initial'
    JOIN evaluations e ON e.answer_id=a.id AND e.is_current
    LEFT JOIN evaluations rv ON rv.approval_id=p.id AND rv.stage='recheck'
    WHERE ap.answer_id IS NOT NULL AND q.snapshot->>'kind'='essay'"""

def pick_instructor(db,course):
    # Use only active, mapped course instructors. Stable oldest assignment wins;
    # this does not create or reassign instructor permissions.
    row=db.execute("""SELECT ci.instructor_id FROM course_instructors ci JOIN users u ON u.id=ci.instructor_id
        JOIN roles r ON r.id=u.role_id WHERE ci.course_id=%s AND u.is_active AND r.name='instructor'
        ORDER BY ci.created_at,ci.instructor_id LIMIT 1""",(course,)).fetchone()
    if not row:raise EssayError(503,"INSTRUCTOR_NOT_ASSIGNED","이 과목에 담당 강사가 아직 배정되지 않았습니다.")
    return row["instructor_id"]

def reason_text(reason,name):
    if not isinstance(reason,str) or not reason.strip() or len(reason)>2000:
        raise EssayError(400,"INVALID_REASON","사유를 입력해 주세요(2,000자 이내).")
    if has_secret(reason):raise EssayError(400,"SECRET_BLOCKED","사유에 인증 정보가 포함되어 있습니다.")
    with checked_question(names=(name,)):return redact(reason).strip()

def admit_grade(dsn,user,answer,reason,request,trace):
    with connect(dsn) as db:
        name=authorize_learner(db,user,True)
        clean=reason_text(reason,name)
        row=db.execute("""SELECT a.id,b.course_id FROM answers a
            JOIN exam_questions q ON q.id=a.exam_question_id AND q.user_id=%s
            JOIN questions b ON b.id=q.question_id AND b.kind='essay'
            JOIN evaluations e ON e.answer_id=a.id AND e.stage='initial'
            LEFT JOIN exam_sessions x ON x.id=q.exam_session_id
            WHERE a.id=%s AND a.submitted_at IS NOT NULL AND q.snapshot->>'kind'='essay'
              AND (q.exam_session_id IS NULL OR (x.ended_at IS NOT NULL AND x.status<>'open'))
            FOR UPDATE OF a""",(user,answer)).fetchone()
        if not row:raise EssayError(404,"ANSWER_NOT_FOUND","채점된 서술형 답안을 찾을 수 없습니다.")
        prior=db.execute(_GRADE_ROW+" AND ap.answer_id=%s AND ap.user_id=%s",(answer,user)).fetchone()
        if prior:
            if prior["appeal_reason"]!=clean:
                raise EssayError(409,"APPEAL_EXISTS","이미 접수한 이의신청이 있습니다.")
            return prior
        instructor=pick_instructor(db,row["course_id"])
        appeal=db.execute("""INSERT INTO appeals(user_id,course_id,answer_id,reason,request_id,trace_id)
            VALUES(%s,%s,%s,%s,%s,%s) RETURNING id""",(user,row["course_id"],answer,clean,request,str(trace))).fetchone()["id"]
        db.execute("INSERT INTO approvals(appeal_id,course_id,instructor_id,thread_id) VALUES(%s,%s,%s,%s)",
            (appeal,row["course_id"],instructor,uuid4()))
        return db.execute(_GRADE_ROW+" AND ap.id=%s",(appeal,)).fetchone()

def _by_approval(dsn,approval,instructor):
    with connect(dsn) as db:
        row=db.execute(_GRADE_ROW+""" AND p.id=%s AND p.instructor_id=%s
            AND EXISTS(SELECT 1 FROM course_instructors ci JOIN users u ON u.id=ci.instructor_id
            JOIN roles r ON r.id=u.role_id WHERE ci.course_id=p.course_id AND ci.instructor_id=p.instructor_id
            AND u.is_active AND r.name='instructor')""",(approval,instructor)).fetchone()
        if not row:raise EssayError(404,"APPROVAL_NOT_FOUND","배정된 승인 건을 찾을 수 없습니다.")
        return row

def _by_appeal(dsn,appeal,user):
    with connect(dsn) as db:
        authorize_learner(db,user)
        row=db.execute(_GRADE_ROW+" AND ap.id=%s AND ap.user_id=%s",(appeal,user)).fetchone()
        if not row:raise EssayError(404,"APPEAL_NOT_FOUND","이의신청 내역을 찾을 수 없습니다.")
        return row

def student_view(row):
    status="decided" if row["applied_at"] else ("ai_review" if row["review_status"]=="queued" else "waiting_instructor")
    out={"id":str(row["appeal_id"]),"appeal_id":str(row["appeal_id"]),"kind":"grade","status":status,
         "initial_score":float(row["initial_score"]),"score":float(row["current_score"]),"max_score":float(row["max_score"])}
    if row["applied_at"]:out.update(decision=row["decision"],reason=row["decision_reason"],final_score=float(row["current_score"]))
    return out

def instructor_view(row):
    snapshot=row["snapshot"]
    rubric="\n".join(f"{r['description']} ({r['points']}점) · 인정: {r.get('accepted') or '-'} · 불인정: {r.get('not_accepted') or '-'}" for r in snapshot["rubric"])
    return {"id":str(row["approval_id"]),"kind":"grade","appeal_id":str(row["appeal_id"]),"title":snapshot.get("code") or "서술형 평가",
      "created_at":row["created_at"].isoformat(),"question_text":snapshot["stem"],"rubric_text":rubric,
      "answer_text":row["response"],"initial_score":float(row["initial_score"]),"max_score":float(row["max_score"]),
      "appeal_reason":row["appeal_reason"],"ai_reason":row["review_reason"] or "AI 재평가 대기 중",
      "suggested_score":float(row["suggested_score"]) if row["suggested_score"] is not None else None,
      "review_status":row["review_status"],"decision":row["decision"]}

def list_grades(dsn,instructor):
    with connect(dsn) as db:
        rows=db.execute(_GRADE_ROW+""" AND p.instructor_id=%s AND p.applied_at IS NULL
            AND EXISTS(SELECT 1 FROM course_instructors ci JOIN users u ON u.id=ci.instructor_id
              JOIN roles r ON r.id=u.role_id WHERE ci.course_id=p.course_id AND ci.instructor_id=p.instructor_id
              AND u.is_active AND r.name='instructor')
            ORDER BY ap.created_at,p.id LIMIT 100""",(instructor,)).fetchall()
        items=[]
        for row in rows:
            item=instructor_view(row)
            # Existing teacher UI expects strings; enrich its AI evidence using the persisted criteria.
            details=db.execute("""SELECT d.criterion_code,d.points,d.score,d.evidence FROM evaluation_details d
              JOIN evaluations e ON e.id=d.evaluation_id WHERE e.approval_id=%s AND e.stage='recheck'
              ORDER BY d.criterion_code""",(row["approval_id"],)).fetchall()
            if details:item["ai_reason"]+="\n"+"\n".join(f"{d['criterion_code']} {d['score']}/{d['points']}점: {d['evidence']}" for d in details)
            items.append(item)
        return items

def make_review(dsn,row,request,trace):
    with connect(dsn) as db:
        model=db.execute("""SELECT id,input_per_million,output_per_million FROM models WHERE active
            AND (model_id='gpt-6.2-sol' OR alias='gpt-6.2-sol')""").fetchall()
    model=model[0] if len(model)==1 else None
    store=GradeReviewStore(dsn,approval_id=row["approval_id"],instructor_id=row["instructor_id"],
       thread_id=row["thread_id"],model_id=model["id"] if model else None,prompt_version="essay-recheck-v2",
       request_id=request,trace_id=trace,embed_query=embed)
    def authorize():
        if not store.authorize_start(row["approval_id"],row["thread_id"]):
            raise PermissionError("Wrong approval")
    adapter=None
    def ask(*args):
        nonlocal adapter
        if model is None:raise ConnectionError("Sol not configured")
        try:
            if adapter is None:
                adapter=provider(dsn,row["user_id"],request,trace,model,feature="essay_recheck",
                      authorize=authorize,approval_id=row["approval_id"],thread_id=row["thread_id"],prompt_version="essay-recheck-v2")
            return adapter(*args)
        except EssayError:raise ConnectionError("Sol review unavailable") from None
    return store,ask

def run_review(dsn,row,request,trace,decision=None):
    store,ask=make_review(dsn,row,request,trace)
    async def execute():
        async with approval_lock(store):
            async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
                g=build(saver=saver,repository=store,ask=ask,kind="grade")
                with trace_context(request_id=request,trace_id=trace,thread_id=store.thread_id,user_id=row["user_id"],approval_id=store.approval_id):
                    if decision is not None:
                        # Validate the assigned teacher's decision before any side effect.
                        store.authorize_resume(store.approval_id,store.thread_id,decision)
                    await start(g,approval_id=store.approval_id,thread_id=store.thread_id,authorize_start=store.authorize_start)
                    if decision is not None:
                        return await resume(g,approval_id=store.approval_id,thread_id=store.thread_id,decision=decision,
                                          authorize_resume=store.authorize_resume)
    return asyncio.run(execute())

def file_grade(dsn,user,answer,reason,request,trace):
    row=admit_grade(dsn,user,answer,reason,request,trace)
    if not row["applied_at"]:
        run_review(dsn,row,request,trace)
    return student_view(_by_appeal(dsn,row["appeal_id"],user))

def get_appeal(dsn,user,appeal):
    return student_view(_by_appeal(dsn,appeal,user))

def decide_grade(dsn,instructor,approval,decision,reason,score,request,trace):
    row=_by_approval(dsn,approval,instructor)
    with connect(dsn) as db:
        name=db.execute("SELECT display_name FROM users WHERE id=%s",(instructor,)).fetchone()["display_name"]
    value={"decision":"maintain" if decision=="keep" else decision,"reason":reason_text(reason,name),"corrected_score":score}
    try:
        result=run_review(dsn,row,request,trace,value)
    except (ValueError,Blocked):raise EssayError(400,"INVALID_DECISION","정정 점수와 사유를 확인해 주세요.") from None
    except PermissionError:raise EssayError(409,"DECISION_CONFLICT","이미 다른 결정이 접수되었거나 승인 권한이 변경되었습니다.") from None
    if not result:raise EssayError(503,"GRADE_CORRECTION_PENDING","성적 정정 처리가 완료되지 않았습니다. 동일 결정으로 다시 시도해 주세요.")
    return {"status":"decided",**result}
