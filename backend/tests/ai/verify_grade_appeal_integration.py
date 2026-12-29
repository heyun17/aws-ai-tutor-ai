"""Real local PG, actual stdio MCP calls, persistent LangGraph and existing HTTP routes.
Model/embedding responses are deterministic fixtures; no external API charges."""
import json,os,threading
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from uuid import uuid4
from fastapi.testclient import TestClient
from verify_essay_integration import fixture,db_query,login,ModelStub
from app.auth.passwords import hash_password
from app.main import app

class ReviewStub(ModelStub):
    def do_POST(self):
        assert self.path=="/v1/chat/completions" and self.headers["Authorization"]=="Bearer local-stub"
        req=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        payload=json.loads(req["messages"][-1]["content"])
        assert req["model"]=="gpt-6.2-sol"
        if "initial_grade" in payload:
            src=payload["sources"][0]
            criteria=[{"code":r["code"],"score":r["points"],"evidence":"답안과 연결 학습 자료를 검토했습니다.",
                "answer_quote":payload["answer"],"citations":[{"chunk_id":src["chunk_id"],"quote":src["body_markdown"][:40]}]}
                for r in payload["rubric"]]
            if payload["answer"]=="위조 근거 검증 답안":criteria[0]["citations"][0]["quote"]="존재하지 않는 자료 인용"
            obj={"criteria":criteria,"reason":"최초 평가와 다르게 항목별 답안과 관련 자료를 확인했습니다."}
        else:
            obj={"criteria":[{"code":r["code"],"score":0,"evidence":"제출된 답안은 해당 기준을 충분히 만족하지 않습니다."} for r in payload["rubric"]],
                 "reason":"최초 채점 테스트 결과입니다."}
        data=json.dumps({"choices":[{"finish_reason":"stop","message":{"content":json.dumps(obj,ensure_ascii=False)}}],
                         "usage":{"prompt_tokens":250,"completion_tokens":100}},ensure_ascii=False).encode()
        self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)

def setup():
    users,units=fixture()
    course=db_query("SELECT course_id FROM units WHERE id=%s",(units[0]["id"],))[0]["course_id"]
    for name in ("teacher","other_teacher"):
        email=f"appeal-{name}-{uuid4().hex[:8]}@example.test"
        password="Local-review-test-123"
        uid=db_query("INSERT INTO users(role_id,email,password_hash,display_name) SELECT id,%s,%s,%s FROM roles WHERE name='instructor' RETURNING id",
                     (email,hash_password(password),name))[0]["id"]
        users[name]={"id":uid,"email":email,"password":password}
        if name=="teacher":
            db_query("""INSERT INTO course_instructors(course_id,instructor_id,created_at)
              VALUES(%s,%s,COALESCE((SELECT min(created_at)-interval '1 day' FROM course_instructors WHERE course_id=%s),now())) RETURNING id""",(course,uid,course))
        else:db_query("INSERT INTO course_instructors(course_id,instructor_id) VALUES(%s,%s) RETURNING id",(course,uid))
    em=db_query("INSERT INTO models(provider,model_id,alias,dimensions) VALUES('bedrock','global.cohere.embed-v4:0','test-embed',1024) ON CONFLICT(alias) DO UPDATE SET active=true RETURNING id")[0]["id"]
    unit=units[0]["id"]
    doc=db_query("INSERT INTO documents(unit_id,code,version,title,object_key,status) VALUES(%s,%s,1,'Test local RAG','fixture','ready') ON CONFLICT(unit_id) DO UPDATE SET status='ready' RETURNING id,version",(unit,"test-review-doc-"+str(unit)))[0]
    sections=db_query("SELECT DISTINCT s.code,s.body_markdown FROM questions q JOIN question_contents qc ON qc.question_id=q.id JOIN sections s ON s.id=qc.section_id WHERE q.unit_id=%s AND s.unit_id=q.unit_id AND q.kind='essay' ORDER BY s.code",(unit,))
    for i,s in enumerate(sections,100):
        db_query("""INSERT INTO document_chunks(document_id,unit_id,version,chunk_index,section_code,body,source,model_id,embedding)
          VALUES(%s,%s,%s,%s,%s,%s,'test-fixture',%s,%s::vector) ON CONFLICT(document_id,version,chunk_index)
          DO UPDATE SET body=EXCLUDED.body,embedding=EXCLUDED.embedding,model_id=EXCLUDED.model_id RETURNING id""",
          (doc["id"],unit,doc["version"],i,s["code"],s["body_markdown"][:300],em,json.dumps([1.0]+[0.0]*1023)))
    return users,unit,course

def verify():
    users,unit,course=setup();user=users["student"]["id"]
    with TestClient(app) as student,TestClient(app) as teacher,TestClient(app) as other,TestClient(app) as stranger,TestClient(app) as admin:
        h=login(student,users["student"]);th=login(teacher,users["teacher"]);oh=login(other,users["other_teacher"]);sh=login(stranger,users["other"]);ah=login(admin,users["admin"])
        def check(c,label):
            assert c,label
            print("PASS",label,flush=True)
        def ok(r):
            assert r.status_code==200,r.text
            return r.json()
        def new_answer(text="버전 관리를 이용하여 이전 데이터를 복구합니다."):
            q=ok(student.post("/api/v1/ai/questions",json={"unit_id":str(unit)},headers=h))["items"][0]
            r=ok(student.post("/api/v1/ai/grade",json={"question_id":q["id"],"answer":text},headers=h))
            assert float(r["score"])==0
            return r["answer_id"],q["max_score"]
        def file(a,reason="채점 기준을 다시 확인해 주세요.",client=student,headers=h):
            return client.post("/api/v1/appeals/grades",json={"answer_id":a,"reason":reason},headers=headers)
        def decision(p,value,client=teacher,headers=th):
            return client.post(f"/api/v1/instructor/approvals/{p}/decision",json=value,headers=headers)
        def current(a):
            return db_query("SELECT score FROM evaluations WHERE answer_id=%s AND is_current",(a,))[0]["score"]
        a,cap=new_answer()
        check(file(a,client=stranger,headers=sh).status_code==404,"foreign answer appeal denied")
        check(file(a,headers={}).status_code==403,"CSRF denied")
        check(file(a,reason="api_key=privateTestKey123456789").status_code==400,"credential in appeal denied")
        filed=ok(file(a))
        check(filed["status"]=="waiting_instructor" and filed["score"]==0 and "suggested_score" not in filed,"student sees pending, original score retained")
        ap=filed["id"]
        p=db_query("SELECT id,thread_id,review_status FROM approvals WHERE appeal_id=%s",(ap,))[0]
        check(p["review_status"]=="ready","actual read MCP + RAG + model proposal accepted")
        check(current(a)==0,"AI proposal never alters official grade")
        ev=db_query("SELECT id,score,is_current FROM evaluations WHERE approval_id=%s AND stage='recheck'",(p["id"],))[0]
        check(float(ev["score"])==cap and not ev["is_current"],"recheck saved as noncurrent evaluation")
        check(bool(db_query("SELECT id FROM evaluation_details WHERE evaluation_id=%s AND evidence LIKE %s",(ev["id"],"%자료 인용:%"))),"answer and source citations persisted")
        check(bool(db_query("SELECT id FROM llm_usage WHERE approval_id=%s AND feature='essay_recheck' AND NOT estimated",(p["id"],))),"review usage tracked separately from tutor")
        check(ok(file(a))["id"]==ap and len(db_query("SELECT id FROM evaluations WHERE approval_id=%s AND stage='recheck'",(p["id"],)))==1,"duplicate appeal returns same review")
        check(len(db_query("SELECT id FROM llm_usage WHERE approval_id=%s AND feature='essay_recheck'",(p["id"],)))==1,"duplicate appeal no second AI request")
        check(file(a,reason="다른 이유").status_code==409,"different duplicate appeal blocked")
        check(stranger.get(f"/api/v1/appeals/{ap}").status_code==404,"other learner cannot inspect appeal")
        check(student.get("/api/v1/instructor/approvals").status_code==403 and admin.get("/api/v1/instructor/approvals").status_code==403,"learner/admin cannot approve")
        items=ok(teacher.get("/api/v1/instructor/approvals"))["items"]
        item=next(x for x in items if x["id"]==str(p["id"]))
        check(item["suggested_score"]==cap and "채점" in item["ai_reason"]+"채점" and "인정" in item["rubric_text"],"existing instructor screen response contract")
        check(not any(x["id"]==str(p["id"]) for x in ok(other.get("/api/v1/instructor/approvals"))["items"]),"unassigned teacher cannot see appeal")
        d={"decision":"correct","reason":"강사 검토 결과","corrected_score":cap-1}
        check(decision(p["id"],d,other,oh).status_code==404,"unassigned teacher cannot decide")
        check(decision(p["id"],{**d,"corrected_score":cap+1}).status_code==400,"beyond maximum rejected")
        check(decision(p["id"],{**d,"reason":" "}).status_code==400,"blank instructor reason rejected")
        final=ok(decision(p["id"],d))
        check(float(final["score"])==cap-1 and float(current(a))==cap-1,"instructor chooses independent score; MCP calls real correction procedure")
        check(len(db_query("SELECT id FROM evaluations WHERE answer_id=%s",(a,)))==3,"initial, recheck, final preserved")
        check(len(db_query("SELECT id FROM audit_logs WHERE approval_id=%s AND action='grade.correct'",(p["id"],)))==1,"one correction audit")
        check(ok(decision(p["id"],d))==final,"repeat approval returns identical final")
        check(len(db_query("SELECT id FROM audit_logs WHERE approval_id=%s AND action='grade.correct'",(p["id"],)))==1,"duplicate correction no duplicate audit")
        check(decision(p["id"],{**d,"corrected_score":cap}).status_code==409,"different decision after approval denied")
        view=ok(student.get(f"/api/v1/appeals/{ap}"))
        check(view["status"]=="decided" and view["final_score"]==cap-1,"student receives final approved score")
        check(not any(x["id"]==str(p["id"]) for x in ok(teacher.get("/api/v1/instructor/approvals"))["items"]),"applied approval removed from pending list")
        a2,_=new_answer();p2=db_query("SELECT id FROM approvals WHERE appeal_id=%s",(ok(file(a2))["id"],))[0]["id"]
        kept=ok(decision(p2,{"decision":"keep","reason":"최초 채점 유지"}))
        check(kept["decision"]=="maintain" and current(a2)==0,"existing UI keep alias maintains original score")
        check(len(db_query("SELECT id FROM evaluations WHERE approval_id=%s AND stage='final'",(p2,)))==0 and len(db_query("SELECT id FROM audit_logs WHERE approval_id=%s AND action='grade.maintain'",(p2,)))==1,"maintain no synthetic final grade, one audit")
        a3,_=new_answer("위조 근거 검증 답안");p3=db_query("SELECT id,review_status FROM approvals WHERE appeal_id=%s",(ok(file(a3))["id"],))[0]
        check(p3["review_status"]=="deferred" and current(a3)==0 and not db_query("SELECT id FROM evaluations WHERE approval_id=%s AND stage='recheck'",(p3["id"],)),"fabricated citation deferred without saving proposal")
        check(ok(decision(p3["id"],{"decision":"keep","reason":"강사가 직접 검토"}))["decision"]=="maintain","deferred AI still permits human decision")
        a4,_=new_answer()
        exam=db_query("INSERT INTO exam_sessions(user_id,course_id,status,started_at,expires_at) VALUES(%s,%s,'open',now(),now()+interval '20 minutes') RETURNING id",(user,course))[0]["id"]
        check(file(a4).status_code==409 and student.get(f"/api/v1/appeals/{ap}").status_code==409,"active mock exam blocks appeal and grade disclosure")
        db_query("UPDATE exam_sessions SET status='closed',ended_at=now() WHERE id=%s RETURNING id",(exam,))
        check(file(a4).status_code==200,"appeal available after mock exam")

if __name__=="__main__":
    stub=ThreadingHTTPServer(("127.0.0.1",0),ReviewStub)
    threading.Thread(target=stub.serve_forever,daemon=True).start()
    os.environ["LITELLM_URL"]=f"http://127.0.0.1:{stub.server_port}"
    os.environ["LITELLM_MASTER_KEY"]="local-stub"
    try:
        with patch("app.ai.appeal_api.embed",return_value=[1.0]+[0.0]*1023):
            verify()
    finally:stub.shutdown()
