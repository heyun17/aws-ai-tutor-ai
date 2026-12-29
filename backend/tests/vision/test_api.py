"""Real auth + HTTP + PostgreSQL integration. Run on a disposable test DB only."""
import json
import os
import sys
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

if "VISION_BACKEND_DIR" in os.environ:
    sys.path.insert(0, os.environ["VISION_BACKEND_DIR"])
from sqlalchemy import text
from sqlalchemy.engine import make_url

if os.getenv("APP_ENV") != "local" or not make_url(os.environ["DATABASE_URL"]).database.endswith("_test"):
    raise SystemExit("Refusing non-local/non-test DB")

from fastapi.testclient import TestClient
from app.main import app
from app.auth.passwords import hash_password
from app.database.session import SessionLocal
from app.vision.router import record_screen_heartbeat, sweep_once
from app.vision.service import utc

results = []
tag = uuid4().hex
password = "Vision-test-only-" + tag
users = {}
course = exam = None


def check(condition, name):
    if not condition:
        results.append({"test": name, "status": "FAIL"})
        raise AssertionError(name)
    results.append({"test": name, "status": "PASS"})
    print("PASS", name, flush=True)


def query(sql, **args):
    with SessionLocal.begin() as db:
        result = db.execute(text(sql), args)
        return result.mappings().all() if result.returns_rows else None


def packet(state="present", sent=None, **kwargs):
    when = sent or utc()
    return dict(exam_session_id=str(exam), state=state, model_version="test-"+tag,
                fps=5, last_inference_at=when.isoformat(), sent_at=when.isoformat(),
                confidence=0.9) | kwargs


def main():
    global course, exam
    for key, role in [("student", "student"), ("other", "student"), ("admin", "admin")]:
        email = f"{key}-{tag}@example.invalid"
        uid = query("""INSERT INTO users(role_id,email,display_name,password_hash)
          SELECT id,:email,:key,:pw FROM roles WHERE name=:role RETURNING id""",
          email=email, key=key, pw=hash_password(password), role=role)[0]["id"]
        users[key] = (uid,email)
    course = query("INSERT INTO courses(code,title) VALUES (:code,'Vision test') RETURNING id",code=tag)[0]["id"]
    exam = query("""INSERT INTO exam_sessions(user_id,course_id,status,started_at,expires_at)
      VALUES (:uid,:course,'open',now(),now()+interval '1 hour') RETURNING id""",
      uid=users["student"][0],course=course)[0]["id"]
    with TestClient(app) as student:
        other, admin = TestClient(app), TestClient(app)
        endpoint = "/api/v1/vision/events"
        hb = "/api/v1/vision/heartbeat"
        view = "/api/v1/admin/vision/status"
        check(student.post(endpoint,json=packet()).status_code==401,"unauthenticated blocked")
        def login(client,key):
            r=client.post("/api/v1/auth/login",json={"email":users[key][1],"password":password},
                          headers={"x-aws-tutor-request":"1"})
            check(r.status_code==200 and bool(r.cookies.get("aws_tutor_session")),key+" genuine cookie login")
            return {"X-CSRF-Token":r.json()["csrf_token"]}
        sh=login(student,"student"); oh=login(other,"other"); ah=login(admin,"admin")
        check(student.post(endpoint,json=packet()).status_code==403,"CSRF missing blocked")
        check(student.post(endpoint,json=packet(),headers={"X-CSRF-Token":"wrong"}).status_code==403,"CSRF invalid blocked")
        check(student.post(endpoint,json=packet(),headers=sh|{"Origin":"https://outside.invalid","Sec-Fetch-Site":"cross-site"}).status_code==403,"cross-origin blocked")
        check(other.post(endpoint,json=packet(),headers=oh).status_code==403,"other student blocked")
        check(admin.post(endpoint,json=packet(),headers=ah).status_code==403,"admin cannot report as student")
        check(student.get(view).status_code==403,"student cannot view admin status")
        check(admin.get(view).status_code==200,"admin authorized")
        def status():
            r=admin.get(view)
            assert r.status_code==200
            return next(x for x in r.json()["items"] if x["exam_session_id"]==str(exam))
        def send(state="present", url=endpoint, **kw):
            r=student.post(url,json=packet(state,**kw),headers=sh)
            assert r.status_code==200,r.text
            return r.json()
        def count():
            return query("SELECT count(*) n FROM vision_events WHERE exam_session_id=:exam",exam=exam)[0]["n"]
        def screen():
            with SessionLocal() as db:
                return record_screen_heartbeat(db,exam,users["student"][0])
        check(status()["state"]=="disconnected","no heartbeat gray")
        check(screen()["state"]=="disconnected","screen alone gray")
        check(send()["state"]=="present","event updates actual DB")
        screen_at=status()["screen_received_at"]
        n=count()
        check(send(url=hb)["state"]=="present" and count()==n,"heartbeat no duplicate transition")
        check(status()["screen_received_at"]==screen_at,"vision never overwrites screen timestamp")
        check(status()["vision_received_at"] is not None,"vision timestamp persisted")
        check(send("away")["color"]=="red","away red")
        check(send()["color"]=="blue","return blue")
        check(send("camera_error",last_inference_at=None)["color"]=="gray","camera error gray")
        check(send()["state"]=="present","camera recovery")
        check(send("inference_error")["state"]=="inference_error","explicit inference failure")
        send()
        for col,secs,expected in [("last_inference_at",16,"inference_error"),
                                 ("vision_received_at",31,"disconnected"),
                                 ("screen_received_at",31,"disconnected")]:
            query(f"UPDATE vision_status SET {col}=:stale WHERE exam_session_id=:exam",
                  stale=utc()-timedelta(seconds=secs),exam=exam)
            check(status()["state"]==expected,col+" timeout")
            sweep_once()
            check(query("SELECT state FROM vision_events WHERE exam_session_id=:exam ORDER BY occurred_at DESC LIMIT 1",exam=exam)[0]["state"]==expected,"sweep records "+col)
            screen();send()
        check(send("away",sent=utc()-timedelta(seconds=2))["state"]=="present","out-of-order packets ignored")
        for bad,name in [(packet("disconnected"),"client cannot invent disconnected"),
                         (packet(confidence=1.1),"invalid confidence"),(packet(fps=-1),"negative fps"),
                         (packet(image="not allowed"),"image field forbidden"),
                         (packet(sent=utc()-timedelta(seconds=31)),"expired timestamp"),
                         (packet(sent=utc()+timedelta(seconds=60)),"future timestamp"),
                         (packet(model_version=" "),"blank version")]:
            check(student.post(endpoint,json=bad,headers=sh).status_code==422,name)
        expected={x["state"]:x["n"] for x in query("SELECT state,count(*) n FROM vision_events WHERE exam_session_id=:exam GROUP BY state",exam=exam)}
        query("UPDATE exam_sessions SET ended_at=now(),status='closed' WHERE id=:exam",exam=exam)
        check(not query("SELECT * FROM vision_status WHERE exam_session_id=:exam",exam=exam),"submit purges live status")
        check(not any(x["exam_session_id"]==str(exam) for x in admin.get(view).json()["items"]),"closed exam absent from admin")
        actual={x["state"]:x["event_count"] for x in query("SELECT state,event_count FROM vision_daily_stats WHERE course_id=:course AND model_version=:model",course=course,model="test-"+tag)}
        check(actual==expected,"submit aggregates exact event counts")
        rows=query("SELECT state,expires_at FROM vision_events WHERE exam_session_id=:exam",exam=exam)
        check(bool(rows) and all(x["state"] not in ("present","away","ended") and x["expires_at"] is not None for x in rows),"only technical events retained")
        check(student.post(hb,json=packet(),headers=sh).status_code==409,"closed exam rejects heartbeat")


if __name__=="__main__":
    try:
        main()
    finally:
        # All fixtures are uniquely named and belong to this disposable DB.
        if exam:
            query("DELETE FROM vision_events WHERE exam_session_id=:exam",exam=exam)
            query("DELETE FROM vision_status WHERE exam_session_id=:exam",exam=exam)
            query("DELETE FROM exam_sessions WHERE id=:exam",exam=exam)
        if course:
            query("DELETE FROM vision_daily_stats WHERE course_id=:course",course=course)
            query("DELETE FROM courses WHERE id=:course",course=course)
        for uid,_ in users.values():
            query("DELETE FROM auth_sessions WHERE user_id=:uid",uid=uid)
            query("DELETE FROM users WHERE id=:uid",uid=uid)
        path=Path(__file__).resolve().parent.parent/"vision_api_results.json"
        path.write_text(json.dumps({"passed":sum(r["status"]=="PASS" for r in results),
                                   "tests":results},indent=2),encoding="utf-8")
        print(f"Results: {path}")
    print(f"API integration PASS ({len(results)} checks)")
