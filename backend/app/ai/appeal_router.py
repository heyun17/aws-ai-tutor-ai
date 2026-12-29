"""Public API paths match existing learner and instructor screens."""
from typing import Literal
from uuid import UUID,uuid4
from decimal import Decimal
from fastapi import APIRouter,Depends,Request
from pydantic import BaseModel
import psycopg
from app.auth.security import Principal,require_roles
from app.learning.common import ApiError,no_store,request_id
from .essay_api import db_dsn,EssayError,connect
from .appeal_api import file_grade,get_appeal,list_grades,decide_grade

from . import guardrail_appeal_api as gr

router=APIRouter(prefix="/api/v1",tags=["appeals"],dependencies=[Depends(no_store)])
student=require_roles("student")
instructor=require_roles("instructor")

class GradeAppeal(BaseModel):
    answer_id:UUID
    reason:str

class GuardrailAppeal(BaseModel):
    trace_id:UUID
    thread_id:UUID

class GradeDecision(BaseModel):
    decision:Literal["correct","keep","maintain","upheld","false_positive"]
    reason:str
    corrected_score:Decimal|None=None

def safe(fn,*args):
    try:return fn(*args)
    except EssayError as e:raise ApiError(e.status,e.code,e.message) from None
    except PermissionError:raise ApiError(403,"FORBIDDEN","검토 권한을 확인할 수 없습니다.") from None
    except (psycopg.Error,ConnectionError,TimeoutError,RuntimeError):raise ApiError(503,"REVIEW_UNAVAILABLE","검토를 완료하지 못했습니다. 잠시 후 다시 시도해 주세요.") from None

@router.post("/appeals/grades")
def submit_appeal(body:GradeAppeal,request:Request,principal:Principal=Depends(student)):
    return safe(file_grade,db_dsn(),principal.user.id,body.answer_id,body.reason,UUID(request_id(request)),uuid4())

@router.post("/appeals/guardrails")
def submit_guardrail(body:GuardrailAppeal,request:Request,principal:Principal=Depends(student)):
    return safe(gr.submit_report,db_dsn(),principal.user.id,body.trace_id,body.thread_id,UUID(request_id(request)))

def appeal_kind(dsn,appeal,user=None,teacher=None):
    with connect(dsn) as db:
        if user is not None:
            row=db.execute("SELECT event_id FROM appeals WHERE id=%s AND user_id=%s",(appeal,user)).fetchone()
        else:
            row=db.execute("SELECT ap.event_id FROM approvals p JOIN appeals ap ON ap.id=p.appeal_id WHERE p.id=%s AND p.instructor_id=%s",(appeal,teacher)).fetchone()
        if not row:raise EssayError(404,"APPEAL_NOT_FOUND","검토 내역을 찾을 수 없습니다.")
        return "guardrail" if row["event_id"] else "grade"

@router.get("/appeals/{appeal_id}")
def appeal_status(appeal_id:UUID,principal:Principal=Depends(student)):
    dsn=db_dsn();user=principal.user.id
    kind=safe(lambda:appeal_kind(dsn,appeal_id,user=user))
    return safe(gr.status if kind=="guardrail" else get_appeal,dsn,user,appeal_id)

@router.get("/instructor/approvals")
def approvals(principal:Principal=Depends(instructor)):
    dsn=db_dsn();teacher=principal.user.id
    return {"items":safe(list_grades,dsn,teacher)+safe(gr.list_guardrails,dsn,teacher)}

@router.post("/instructor/approvals/{approval_id}/decision")
def decision(approval_id:UUID,body:GradeDecision,request:Request,principal:Principal=Depends(instructor)):
    dsn=db_dsn();teacher=principal.user.id
    kind=safe(lambda:appeal_kind(dsn,approval_id,teacher=teacher))
    return safe(gr.decide if kind=="guardrail" else decide_grade,dsn,teacher,approval_id,body.decision,body.reason,
                body.corrected_score,UUID(request_id(request)),uuid4())
