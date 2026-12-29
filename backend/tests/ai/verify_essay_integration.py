"""Run against a disposable local PostgreSQL seeded with the existing v9.4 bank.
The HTTP model service is deterministic, not an evaluation of actual Sol accuracy.
"""
import json, os, threading
from concurrent.futures import ThreadPoolExecutor
from psycopg.types.json import Jsonb
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from uuid import uuid4
from sqlalchemy.engine import make_url
import psycopg
from psycopg.rows import dict_row
from fastapi.testclient import TestClient

URL=make_url(os.environ["DATABASE_URL"])
assert os.environ.get("APP_ENV")=="local" and URL.host in ("127.0.0.1","localhost") and URL.database.endswith("_test")
DSN=URL.set(drivername="postgresql").render_as_string(hide_password=False)

class ModelStub(BaseHTTPRequestHandler):
    def do_POST(self):
        assert self.path=="/v1/chat/completions"
        assert self.headers.get("Authorization")=="Bearer local-stub"
        req=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert req["model"]=="gpt-6.2-sol" and req["response_format"]=={"type":"json_object"}
        payload=json.loads(req["messages"][-1]["content"])
        if payload["answer"]=="잘못된 모델 응답 검사":
            content={"criteria":[],"reason":"잘못된 결과 테스트"}
        else:
            full=payload["answer"]==payload["model_answer"] or payload["answer"]=="브라우저 테스트 답안입니다."
            content={"criteria":[{"code":r["code"],"score":r["points"] if full else 0,
                                   "evidence":"제출된 답안의 내용을 기준과 대조하여 확인했습니다."}
                                  for r in payload["rubric"]],"reason":"항목별 점수의 합으로 채점했습니다."}
        data=json.dumps({"choices":[{"finish_reason":"stop","message":{"content":json.dumps(content,ensure_ascii=False)}}],
                         "usage":{"prompt_tokens":200,"completion_tokens":50}},ensure_ascii=False).encode()
        self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
    def log_message(self,*_):pass

def start_stub():
    server=ThreadingHTTPServer(("127.0.0.1",0),ModelStub)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    os.environ["LITELLM_URL"]=f"http://127.0.0.1:{server.server_port}"
    os.environ["LITELLM_MASTER_KEY"]="local-stub"
    return server

def fixture():
    from app.auth.passwords import hash_password
    users={}
    password="Local-essay-test-123"
    with psycopg.connect(DSN,row_factory=dict_row) as db:
        units=db.execute("SELECT id,code FROM units ORDER BY code").fetchall()
        assert len(units)>=5
        model=db.execute("INSERT INTO models(provider,model_id,alias,input_per_million,output_per_million) VALUES('openai','gpt-6.2-sol','gpt-6.2-sol',1,2) ON CONFLICT(alias) DO UPDATE SET active=true RETURNING id").fetchone()["id"]
        for name,role in (("student","student"),("other","student"),("admin","admin"),("browser","student")):
            email=f"essay-{name}-{uuid4().hex[:8]}@example.test"
            uid=db.execute("INSERT INTO users(role_id,email,password_hash,display_name) SELECT id,%s,%s,%s FROM roles WHERE name=%s RETURNING id",(email,hash_password(password),f"테스트{name}",role)).fetchone()["id"]
            users[name]={"id":uid,"email":email,"password":password}
            if role=="student":
                db.execute("INSERT INTO learning_progress(user_id,unit_id,completed_at) VALUES(%s,%s,now())",(uid,units[0]["id"]))
    return users,units

def db_query(sql,args=()):
    with psycopg.connect(DSN,row_factory=dict_row) as db:
        return db.execute(sql,args).fetchall()

def login(client,user):
    r=client.post("/api/v1/auth/login",json={k:user[k] for k in ("email","password")},headers={"x-aws-tutor-request":"1"})
    assert r.status_code==200,r.text
    return {"X-CSRF-Token":r.json()["csrf_token"]}

def verify(users,units):
    from app.main import app
    first,second=map(lambda x:str(x["id"]),units[:2])
    user=users["student"]["id"]
    with TestClient(app) as client,TestClient(app) as other,TestClient(app) as admin:
        def check(cond, label):
            assert cond,label
            print("PASS",label,flush=True)
        check(client.post("/api/v1/ai/questions",json={"unit_id":first}).status_code==401,"anonymous blocked")
        h=login(client,users["student"]);oh=login(other,users["other"]);ah=login(admin,users["admin"])
        def issue(unit=first,headers=h,who=client):
            return who.post("/api/v1/ai/questions",json={"unit_id":unit},headers=headers)
        def grade(id,answer,who=client,headers=h):
            return who.post("/api/v1/ai/grade",json={"question_id":id,"answer":answer},headers=headers)
        check(issue(headers={}).status_code==403,"CSRF blocked")
        check(issue(headers=ah,who=admin).status_code==403,"admin cannot issue as learner")
        check(issue(second).status_code==403,"incomplete unit blocked")
        r=issue();check(r.status_code==200,"completed unit issued")
        items=r.json()["items"]
        check(len(items)==2 and all(set(q)=={"id","question_id","code","stem","max_score"} for q in items),"2 bank questions, total points only")
        check(r.headers.get("Cache-Control")=="no-store","no-cache issue")
        q=items[0];qid=q["id"];snap=db_query("SELECT snapshot FROM exam_questions WHERE id=%s",(qid,))[0]["snapshot"]
        answer=snap["model_answer"]
        check(grade(qid,answer,other,oh).status_code==404,"cross-account grading blocked")
        check(grade(qid," ").status_code==400,"blank answer blocked")
        check(grade(qid,"api_key=secretTest12345678").status_code==400,"credential blocked")
        r=grade(qid,answer);check(r.status_code==200,"grade with Sol contract HTTP 200")
        grade1=r.json();check(float(grade1["score"])==q["max_score"] and grade1["model_answer"]==answer and all("accepted" in c and "not_accepted" in c for c in grade1["criteria"]),"score, rubric, evidence and model answer after grading")
        check(r.headers.get("Cache-Control")=="no-store","no-cache grade")
        before=db_query("SELECT count(*) n FROM llm_usage WHERE user_id=%s",(user,))[0]["n"]
        again=grade(qid,answer);check(again.status_code==200 and again.json()["replayed"] and again.json()["answer_id"]==grade1["answer_id"],"same submission replays stored score")
        check(db_query("SELECT count(*) n FROM llm_usage WHERE user_id=%s",(user,))[0]["n"]==before,"no extra model charge for same submission")
        check(grade(qid,"새로운 다른 답안").status_code==409,"changed answer cannot overwrite existing attempt")
        retry=issue().json()["items"][0];check(retry["code"]==q["code"] and retry["id"]!=qid,"same bank question reissued with new attempt")
        r=grade(retry["id"],"새로운 다른 답안");check(r.status_code==200 and float(r.json()["score"])==0,"new attempt graded independently")
        saved=db_query("SELECT a.id,e.score FROM answers a JOIN evaluations e ON a.id=e.answer_id JOIN exam_questions q ON q.id=a.exam_question_id WHERE q.user_id=%s ORDER BY a.submitted_at",(user,))
        check(len(saved)==2 and float(saved[0]["score"])==q["max_score"] and float(saved[1]["score"])==0,"previous answer and score preserved in PostgreSQL")
        check(db_query("SELECT count(*) n FROM evaluation_details d JOIN evaluations e ON e.id=d.evaluation_id JOIN answers a ON a.id=e.answer_id JOIN exam_questions q ON q.id=a.exam_question_id WHERE q.user_id=%s",(user,))[0]["n"]==2*len(snap["rubric"]),"itemized grades persisted")
        check(db_query("SELECT count(*) n FROM llm_usage WHERE user_id=%s AND feature='essay_grade' AND cost_usd>0",(user,))[0]["n"]==before+1,"separate grading usage metering")
        p=client.get("/api/v1/progress");check(p.status_code==200 and p.json()["units"][0]["essay"]["score"]==0,"progress shows latest graded attempt")
        badid=items[1]["id"]
        bad=grade(badid,"잘못된 모델 응답 검사");check(bad.status_code==503,"invalid model data deferred")
        check(not db_query("SELECT e.id FROM evaluations e JOIN answers a ON a.id=e.answer_id WHERE a.exam_question_id=%s",(badid,)),"invalid grade not saved")
        exam=db_query("INSERT INTO exam_sessions(user_id,course_id,status,started_at,expires_at) SELECT %s,course_id,'open',now(),now()+interval '20 minutes' FROM units WHERE id=%s RETURNING id",(user,first))[0]["id"]
        check(issue().status_code==409 and grade(qid,answer).status_code==409,"mock exam blocks issue and grade replay")
        db_query("UPDATE exam_sessions SET status='closed',ended_at=now() WHERE id=%s RETURNING id",(exam,))
        check(issue().status_code==200,"practice reenabled after mock exam")
        # Direct database test: malformed grades must be rejected even if application validation is bypassed.
        invalid_answer=db_query("SELECT a.id FROM answers a WHERE a.exam_question_id=%s",(badid,))[0]["id"]
        model_id=db_query("SELECT id FROM models WHERE alias='gpt-6.2-sol'")[0]["id"]
        try:
            db_query("CALL save_essay_grade(%s,%s,%s,%s,%s,%s,NULL::jsonb)",
                     (invalid_answer,user,model_id,uuid4(),"test",Jsonb({"model":"gpt-6.2-sol","score":"999","max_score":"5","reason":"invalid","criteria":[]})))
        except psycopg.errors.CheckViolation:
            print("PASS PostgreSQL procedure independently rejects malformed grade",flush=True)
        else:raise AssertionError("database accepted malformed grade")
        # Simultaneous duplicate requests must not pay twice.
        dup=issue().json()["items"][0]
        before=db_query("SELECT count(*) n FROM llm_usage WHERE user_id=%s",(user,))[0]["n"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies=list(pool.map(lambda _:grade(dup["id"],answer),range(2)))
        check(all(x.status_code==200 for x in replies) and sum(x.json()["replayed"] for x in replies)==1,"parallel duplicate returns one stored evaluation")
        check(db_query("SELECT count(*) n FROM llm_usage WHERE user_id=%s",(user,))[0]["n"]==before+1,"parallel duplicate produces one model request")
        # Exercise actual bank issue API in all five units, not only U01.
        other_id=users["other"]["id"]
        all_codes=set()
        for u in units[:5]:
            db_query("INSERT INTO learning_progress(user_id,unit_id,completed_at) VALUES(%s,%s,now()) ON CONFLICT DO NOTHING RETURNING id",(other_id,u["id"]))
            res=issue(str(u["id"]),oh,other)
            assert res.status_code==200,res.text
            issued=res.json()["items"]
            assert len(issued)==2 and all(x["code"].startswith(u["code"]+"-") for x in issued)
            all_codes.update(x["code"] for x in issued)
        check(len(all_codes)==10,"all 10 existing essay questions issued across 5 completed units")
        check(not db_query("SELECT id FROM exam_questions WHERE user_id=%s AND exam_session_id IS NOT NULL",(user,)),"practice separate from mock exam scores")

if __name__=="__main__":
    stub=start_stub()
    try:
        users,units=fixture()
        verify(users,units)
        # Browser fixture intentionally uses a separate learner.
        if os.getenv("BROWSER_FIXTURE"):
            with open(os.environ["BROWSER_FIXTURE"],"w") as f:
                json.dump({"email":users["browser"]["email"],"password":users["browser"]["password"],"id":str(users["browser"]["id"]),"unit":units[0]["code"]},f)
    finally:stub.shutdown()
