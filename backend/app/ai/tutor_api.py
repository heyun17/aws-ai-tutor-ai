"""Authenticated AI tutor endpoints using the shared LMS schema and metered graph."""
import asyncio
import json
import os
import re
from uuid import UUID
import httpx
import psycopg
from psycopg.types.json import Jsonb
from .essay_api import connect, authorize_learner, active_exam, EssayError
from .engine.service import tutor_service
from .engine.metered_gateway import make_metered_model_call
from .engine.policy import checked_question, redact
from .engine.trace_hooks import trace_context
from app.database.session import SessionLocal

def open_thread(dsn,user,unit,thread):
    with connect(dsn) as db:
        name=authorize_learner(db,user,True)
        if thread is not None:
            row=db.execute("""SELECT c.id,c.unit_id,u.course_id FROM chat_sessions c
                JOIN units u ON u.id=c.unit_id WHERE c.id=%s AND c.user_id=%s""",(thread,user)).fetchone()
            if not row or (unit is not None and row["unit_id"]!=unit):
                raise EssayError(404,"THREAD_NOT_FOUND","대화를 찾을 수 없습니다.")
        else:
            if unit is None:raise EssayError(400,"UNIT_REQUIRED","학습 단원을 선택해 주세요.")
            u=db.execute("SELECT course_id FROM units WHERE id=%s",(unit,)).fetchone()
            if not u:raise EssayError(404,"UNIT_NOT_FOUND","단원을 찾을 수 없습니다.")
            thread=db.execute("INSERT INTO chat_sessions(user_id,unit_id) VALUES(%s,%s) RETURNING id",(user,unit)).fetchone()["id"]
            row={"id":thread,"unit_id":unit,"course_id":u["course_id"]}
        return {**row,"name":name}

def prompt_bound(model,system,payload):
    # Conservative byte-token bound plus chat framing overhead. Actual provider-reported
    # tokens replace the reservation; this is not an input length or output quota.
    return len(system.encode("utf-8"))+len(payload.encode("utf-8"))+256

def _model_capacities():
    raw=os.getenv("LITELLM_MODEL_CAPACITIES")
    if not raw:return {}
    try:
        caps=json.loads(raw)
        if not isinstance(caps,dict):raise ValueError
        if any(k not in {"gpt-6-luna","gpt-6.2-sol"} or type(v) is not int or v<1 for k,v in caps.items()):raise ValueError
        return caps
    except (ValueError,TypeError):raise EssayError(503,"AI_CAPACITY_NOT_READY","모델 출력 용량 설정을 확인해 주세요.") from None

def _public(result,thread,trace):
    status=result.get("status")
    rule=result.get("rule")
    out={"status":status,"blocked":status=="blocked","rule_id":rule,"thread_id":str(thread),"trace_id":str(trace),
         "answer":result.get("answer") or "","sources":result.get("sources",[]),"diagram":result.get("diagram")}
    if result.get("notice"):
        out["notice"]=result["notice"]
        out["answer"]+="\n\n"+result["notice"]
    if result.get("provenance"):out["provenance"]=result["provenance"]
    if "quiz" in result:
        q=result["quiz"];out["quiz"]=q
        out["answer"]=q["stem"]+"\n\n"+"\n".join(f'{c["key"]}. {c["text"]}' for c in q["choices"])+"\n\nA, B, C, D 중 하나를 보내 주세요."
        if out.get("notice"):out["answer"]+="\n\n"+out["notice"]
    if "quiz_id" in result:
        out.update({k:result[k] for k in ("quiz_id","selected","correct","answer_key","explanation","official_score")})
        out["answer"]=("정답입니다." if result["correct"] else "오답입니다.")+f' 정답: {result["answer_key"]}\n\n'+result["explanation"]
    if result.get("event_id"):out["event_id"]=result["event_id"]
    return out

def persist_turn(dsn,user,thread,request,trace,name,message,data):
    with connect(dsn) as db:
        # Final exposure and persistence are serialized with exam start.
        authorize_learner(db,user,True)
        if not db.execute("SELECT 1 FROM chat_sessions WHERE id=%s AND user_id=%s",(thread,user)).fetchone():
            raise EssayError(404,"THREAD_NOT_FOUND","대화를 찾을 수 없습니다.")
        with checked_question(names=(name,)):
            masked=redact(message)
        db.execute("INSERT INTO chat_messages(thread_id,request_id,trace_id,speaker,body,blocked) VALUES(%s,%s,%s,'student',%s,%s)",
                   (thread,request,str(trace),masked,data["blocked"]))
        mid=db.execute("""INSERT INTO chat_messages(thread_id,request_id,trace_id,speaker,body,sources,diagram,blocked)
                        VALUES(%s,%s,%s,'assistant',%s,%s,%s,%s) RETURNING id""",
                       (thread,request,str(trace),data["answer"],Jsonb(data["sources"]),Jsonb(data["diagram"]),data["blocked"])).fetchone()["id"]
        db.execute("UPDATE retrieval_logs SET message_id=%s WHERE request_id=%s AND message_id IS NULL",(mid,request))
        db.execute("UPDATE chat_sessions SET updated_at=now() WHERE id=%s",(thread,))

def chat_turn(dsn,user,*,unit,thread,message,mode,action,quiz_id,choice,request,trace,replay=False,exception_rule=None):
    context=open_thread(dsn,user,unit,thread)
    thread,unit,course,name=(context[k] for k in ("id","unit_id","course_id","name"))
    base=(os.getenv("LITELLM_BASE_URL") or os.getenv("LITELLM_URL") or "").rstrip("/")
    if base.endswith("/v1"):base=base[:-3]
    key=os.getenv("LITELLM_API_KEY") or os.getenv("LITELLM_MASTER_KEY")
    if not base or not key:raise EssayError(503,"AI_NOT_READY","AI 튜터 연결이 준비되지 않았습니다.")
    token=os.getenv("MCP_SERVICE_TOKEN")
    headers={"x-user-id":str(user),"x-role":"student","x-course-id":str(course),"x-thread-id":str(thread),
             "x-request-id":str(request),"x-trace-id":str(trace)}
    if token:headers["Authorization"]="Bearer "+token
    def exam():
        with connect(dsn) as db:return active_exam(db,user)
    def owns(value):
        with connect(dsn) as db:
            return bool(db.execute("SELECT 1 FROM chat_sessions WHERE id=%s AND user_id=%s AND unit_id=%s",
                                   (value,user,unit)).fetchone())
    async def invoke():
        with httpx.Client(base_url=base,headers={"Authorization":"Bearer "+key},timeout=90,trust_env=False) as client:
            ask=make_metered_model_call(SessionLocal,client,user_id=user,thread_id=thread,request_id=request,
                       trace_id=trace,count_full_prompt=prompt_bound,prompt_version="tutor-v2",model_output_limits=_model_capacities())
            with psycopg.connect(dsn,autocommit=True) as db:
                async with tutor_service(dsn,db,client,headers,unit,owns_thread=owns,exam_active=exam,
                                         model_call=ask,practice=mode=="exam",replay=replay,exception_rule=exception_rule) as turn:
                    return await turn(action,question=message,quiz_id=quiz_id or "",choice=choice or "")
    try:
        with trace_context(request_id=request,thread_id=thread,trace_id=trace,user_id=user):
            result=asyncio.run(invoke())
    except (httpx.HTTPError,ValueError,ConnectionError,TimeoutError) as exc:
        raise EssayError(503,"TUTOR_UNAVAILABLE","AI 튜터에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.") from None
    data=_public(result,thread,trace)
    if data["blocked"] and data["rule_id"]=="exam":
        raise EssayError(409,"EXAM_ACTIVE","모의시험 중에는 AI 튜터를 사용할 수 없습니다.")
    if not replay:
        persist_turn(dsn,user,thread,request,trace,name,message or ("이해도 확인 문제 요청" if action=="quiz_create" else "이해도 확인 답안 제출"),data)
    if data["blocked"] and data["rule_id"]=="quota":
        raise EssayError(429,"TUTOR_QUOTA",data["answer"])
    return data
