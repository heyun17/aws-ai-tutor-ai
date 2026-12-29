"""Team's existing auth/CSRF dependencies and API error shape."""
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from app.auth.security import Principal, require_roles
from app.learning.common import ApiError, no_store, request_id
from .essay_api import db_dsn, issue_essays, submit_essay, EssayError

router=APIRouter(prefix='/api/v1/ai',tags=['ai'],dependencies=[Depends(no_store)])
student=require_roles('student')

class IssueRequest(BaseModel):
    unit_id:UUID
class GradeRequest(BaseModel):
    question_id:UUID
    answer:str

@router.post('/questions')
def questions(body:IssueRequest,principal:Principal=Depends(student)):
    try:return issue_essays(db_dsn(),principal.user.id,body.unit_id)
    except EssayError as e:raise ApiError(e.status,e.code,e.message) from None

@router.post('/grade')
def grade(body:GradeRequest,request:Request,principal:Principal=Depends(student)):
    try:return submit_essay(db_dsn(),principal.user.id,body.question_id,body.answer,UUID(request_id(request)),uuid4())
    except EssayError as e:raise ApiError(e.status,e.code,e.message) from None

from typing import Literal
from pydantic import model_validator
from .tutor_api import chat_turn

class ChatRequest(BaseModel):
    message: str = ""
    mode: Literal["learn","exam"] = "learn"
    unit_id: UUID | None = None
    thread_id: UUID | None = None
    action: Literal["chat","quiz_create","quiz_answer"] = "chat"
    quiz_id: UUID | None = None
    choice: Literal["A","B","C","D"] | None = None

    @model_validator(mode="after")
    def valid_action(self):
        if self.action=="chat" and not self.message.strip():raise ValueError("질문을 입력하세요.")
        if self.action=="quiz_answer" and (not self.thread_id or not self.quiz_id or not self.choice):
            raise ValueError("문제와 답안을 선택해 주세요.")
        return self

@router.post("/chat")
def chat(body:ChatRequest,request:Request,principal:Principal=Depends(student)):
    try:
        return chat_turn(db_dsn(),principal.user.id,unit=body.unit_id,thread=body.thread_id,
            message=body.message.strip(),mode=body.mode,action=body.action,quiz_id=str(body.quiz_id) if body.quiz_id else None,
            choice=body.choice,request=UUID(request_id(request)),trace=uuid4())
    except EssayError as e:raise ApiError(e.status,e.code,e.message) from None
