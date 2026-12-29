-- 01, 02 실행 후 개발 DB에서만 실행. 테스트 행은 모두 롤백된다.
BEGIN;
DO $$
DECLARE
 c uuid; u uuid; learner uuid; teacher uuid; ex uuid; item uuid; ans uuid;
 a uuid; p uuid; d uuid; m uuid; v uuid; ch uuid; req uuid:=gen_random_uuid();
BEGIN
 SELECT id INTO STRICT c FROM courses WHERE code='SAA-C03';
 SELECT id INTO STRICT u FROM units WHERE course_id=c AND code='U01';
 IF (SELECT count(*) FROM sections s JOIN units t ON t.id=s.unit_id WHERE t.course_id=c)<>50
 OR (SELECT count(*) FROM questions WHERE course_id=c AND kind='mcq')<>80
 OR (SELECT count(*) FROM questions WHERE course_id=c AND kind='essay')<>10
 THEN RAISE EXCEPTION 'seed mismatch'; END IF;
 IF (SELECT count(*) FROM questions WHERE course_id=c AND code LIKE 'MX-Q%')<>30 THEN RAISE EXCEPTION 'mock count'; END IF;
 IF (SELECT count(*) FROM question_contents qc JOIN questions q ON q.id=qc.question_id WHERE q.course_id=c)<>174 THEN RAISE EXCEPTION 'question links'; END IF;
 IF (SELECT count(*) FROM evaluation_questions e JOIN questions q ON q.id=e.question_id WHERE q.course_id=c AND q.answer_key=e.expected AND q.choices=e.payload->'choices')<>30 THEN RAISE EXCEPTION 'evaluation mismatch'; END IF;
 IF (SELECT count(*) FROM evaluation_questions WHERE question_id IS NOT NULL AND code ~ '^U0[1-5]-E0[12]$')<>10 THEN RAISE EXCEPTION 'essay eval mismatch'; END IF;
 INSERT INTO questions(course_id,unit_id,code,source_type,kind,stem,max_score) VALUES(c,u,'TEST-ESSAY','ai_generated','essay','test',5);
 INSERT INTO grading_criteria(question_id,code,points,description) SELECT id,'R1',5,'test' FROM questions WHERE course_id=c AND code='TEST-ESSAY';
 IF EXISTS(SELECT q.id FROM questions q LEFT JOIN grading_criteria g ON g.question_id=q.id
 WHERE q.course_id=c AND q.kind='essay' GROUP BY q.id HAVING sum(g.points) IS DISTINCT FROM q.max_score)
 THEN RAISE EXCEPTION 'rubric mismatch'; END IF;
 INSERT INTO users(role_id,email,display_name,password_hash) SELECT id,req::text||'@example.invalid','test','disabled' FROM roles WHERE name='student' RETURNING id INTO learner;
 INSERT INTO users(role_id,email,display_name,password_hash) SELECT id,'t'||req||'@example.invalid','test','disabled' FROM roles WHERE name='instructor' RETURNING id INTO teacher;
 INSERT INTO course_instructors(course_id,instructor_id) VALUES(c,teacher);
 INSERT INTO learning_progress(user_id,unit_id) VALUES(learner,u);
 BEGIN
 INSERT INTO learning_progress(user_id,unit_id) VALUES(learner,u);
 RAISE EXCEPTION 'duplicate progress';
 EXCEPTION WHEN unique_violation THEN NULL; END;
 INSERT INTO models(provider,model_id,alias,dimensions) VALUES('test','test',req::text,3) RETURNING id INTO m;
 INSERT INTO documents(unit_id,code,version,title,object_key) VALUES(u,'saa-u01',7,'test','test') RETURNING id INTO d;
 INSERT INTO document_chunks(document_id,unit_id,version,chunk_index,section_code,body,source,model_id,embedding)
 VALUES(d,u,7,0,'U01-S01','test','test',m,'[1,2,3]') RETURNING id INTO ch;
 BEGIN
 INSERT INTO document_chunks(document_id,unit_id,version,chunk_index,section_code,body,source,model_id,embedding)
 VALUES(d,u,7,0,'U01-S01','test','test',m,'[1,2,3]');
 RAISE EXCEPTION 'duplicate chunk';
 EXCEPTION WHEN unique_violation THEN NULL; END;
 INSERT INTO retrieval_logs(request_id,search_id,chunk_id,source_snapshot,rank_no,used) VALUES(req,req,ch,'{"code":"U01-S01"}',1,true);
 DELETE FROM document_chunks WHERE id=ch;
 IF NOT EXISTS(SELECT 1 FROM retrieval_logs WHERE request_id=req AND chunk_id IS NULL AND source_snapshot->>'code'='U01-S01') THEN RAISE EXCEPTION 'lost source'; END IF;
 INSERT INTO exam_sessions(user_id,course_id,status) VALUES(learner,c,'open') RETURNING id INTO ex;
 INSERT INTO exam_questions(user_id,exam_session_id,question_id,max_score,snapshot)
 SELECT learner,ex,q.id,q.max_score,to_jsonb(q)||jsonb_build_object('rubric',(SELECT jsonb_agg(g) FROM grading_criteria g WHERE g.question_id=q.id))
 FROM questions q WHERE course_id=c AND code='TEST-ESSAY' RETURNING id INTO item;
 INSERT INTO answers(exam_question_id,response) VALUES(item,'"test"') RETURNING id INTO ans;
 BEGIN
 INSERT INTO evaluations(answer_id,stage,score,max_score) VALUES(ans,'initial',6,5);
 RAISE EXCEPTION 'range error';
 EXCEPTION WHEN check_violation THEN NULL; END;
 INSERT INTO evaluations(answer_id,stage,score,max_score,is_current) VALUES(ans,'initial',3,5,true);
 INSERT INTO appeals(user_id,course_id,answer_id,reason,request_id,trace_id) VALUES(learner,c,ans,'test',req,'test') RETURNING id INTO a;
 INSERT INTO approvals(appeal_id,course_id,instructor_id,thread_id) VALUES(a,c,teacher,req) RETURNING id INTO p;
 INSERT INTO evaluations(answer_id,stage,approval_id,score,max_score) VALUES(ans,'recheck',p,4,5);
 UPDATE approvals SET decision='correct',corrected_score=4,reason='test',decided_at=now() WHERE id=p;
 UPDATE evaluations SET is_current=false WHERE answer_id=ans;
 INSERT INTO evaluations(answer_id,stage,approval_id,score,max_score,is_current) VALUES(ans,'final',p,4,5,true);
 BEGIN
 INSERT INTO evaluations(answer_id,stage,approval_id,score,max_score) VALUES(ans,'final',p,4,5);
 RAISE EXCEPTION 'duplicate correction';
 EXCEPTION WHEN unique_violation THEN NULL; END;
 INSERT INTO vision_status(exam_session_id,state) VALUES(ex,'present');
 INSERT INTO vision_events(exam_session_id,state,model_version,occurred_at) SELECT ex,s,req::text,now() FROM unnest(ARRAY['present','away','camera_error']) s;
 UPDATE exam_sessions SET status='closed',ended_at=now() WHERE id=ex;
 UPDATE exam_sessions SET ended_at=ended_at WHERE id=ex;
 IF EXISTS(SELECT 1 FROM vision_status WHERE exam_session_id=ex)
 OR (SELECT count(*) FROM vision_events WHERE exam_session_id=ex)<>1
 OR (SELECT sum(event_count) FROM vision_daily_stats WHERE model_version=req::text)<>3
 OR NOT EXISTS(SELECT 1 FROM vision_events WHERE exam_session_id=ex AND state='camera_error' AND expires_at=now()+interval '168 hours')
 THEN RAISE EXCEPTION 'vision close failed'; END IF;
 UPDATE vision_events SET expires_at=now() WHERE exam_session_id=ex;
 UPDATE vision_daily_stats SET day=(now() AT TIME ZONE 'Asia/Seoul')::date-90 WHERE model_version=req::text;
 PERFORM purge_vision();
 IF EXISTS(SELECT 1 FROM vision_events WHERE exam_session_id=ex) OR EXISTS(SELECT 1 FROM vision_daily_stats WHERE model_version=req::text) THEN RAISE EXCEPTION 'purge failed'; END IF;
END $$;
ROLLBACK;
