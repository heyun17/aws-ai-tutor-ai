-- Run after shared schema. The decision must already be recorded by the trusted HITL API.
CREATE OR REPLACE PROCEDURE apply_grade_correction(
    IN p_approval_id uuid, IN p_instructor_id uuid, IN p_thread_id uuid,
    IN p_request_id uuid, IN p_trace_id text, INOUT p_result jsonb
)
LANGUAGE plpgsql SECURITY INVOKER AS $$
DECLARE
    review record; old_grade record; new_id uuid;
BEGIN
    SELECT p.decision,p.corrected_score,p.reason,p.decided_at,p.applied_at,
           a.id AS answer_id,q.max_score,q.exam_session_id
      INTO review
    FROM approvals p JOIN appeals ap ON ap.id=p.appeal_id AND ap.course_id=p.course_id
    JOIN answers a ON a.id=ap.answer_id
    JOIN exam_questions q ON q.id=a.exam_question_id AND q.user_id=ap.user_id
    JOIN questions original ON original.id=q.question_id AND original.course_id=p.course_id
    JOIN course_instructors ci ON ci.course_id=p.course_id AND ci.instructor_id=p.instructor_id
    JOIN users u ON u.id=ci.instructor_id AND u.is_active
    JOIN roles r ON r.id=u.role_id AND r.name='instructor'
    LEFT JOIN exam_sessions x ON x.id=q.exam_session_id
    WHERE p.id=p_approval_id AND p.instructor_id=p_instructor_id AND p.thread_id=p_thread_id
      AND p.review_status IN ('ready','deferred') AND q.snapshot->>'kind'='essay' AND a.submitted_at IS NOT NULL
      AND (q.exam_session_id IS NULL OR (x.ended_at IS NOT NULL AND x.status<>'open'))
    FOR UPDATE OF p,a;
    IF NOT FOUND THEN RAISE EXCEPTION 'approval not authorized' USING ERRCODE='42501'; END IF;
    IF review.decision IS DISTINCT FROM 'correct' OR review.decided_at IS NULL
        OR review.corrected_score IS NULL OR review.corrected_score::text IN ('NaN','Infinity','-Infinity')
        OR review.corrected_score<0 OR review.corrected_score>review.max_score
        OR NULLIF(btrim(review.reason),'') IS NULL
        OR p_request_id IS NULL OR NULLIF(btrim(p_trace_id),'') IS NULL
    THEN RAISE EXCEPTION 'valid instructor correction approval required' USING ERRCODE='23514'; END IF;

    IF review.applied_at IS NOT NULL THEN
        SELECT id INTO new_id FROM evaluations WHERE approval_id=p_approval_id AND stage='final';
        IF new_id IS NULL THEN RAISE EXCEPTION 'applied correction missing evaluation'; END IF;
    ELSE
        SELECT id,score INTO old_grade FROM evaluations
          WHERE answer_id=review.answer_id AND is_current FOR UPDATE;
        IF NOT FOUND OR NOT EXISTS(SELECT 1 FROM evaluations
          WHERE answer_id=review.answer_id AND stage='initial')
        THEN RAISE EXCEPTION 'no current initial/final grade'; END IF;

        UPDATE evaluations SET is_current=false WHERE id=old_grade.id;
        INSERT INTO evaluations(answer_id,stage,approval_id,score,max_score,reason,request_id,is_current)
        VALUES(review.answer_id,'final',p_approval_id,review.corrected_score,review.max_score,
               review.reason,p_request_id,true) RETURNING id INTO new_id;
        -- The instructor has approved a total, not AI-invented criterion scores.
        -- Preserve initial/recheck detail records; no synthetic final criterion details.
        INSERT INTO audit_logs(request_id,trace_id,user_id,thread_id,exam_session_id,approval_id,
                               action,entity_type,entity_id,changes)
        VALUES(p_request_id,p_trace_id,p_instructor_id,p_thread_id,review.exam_session_id,p_approval_id,
          'grade.correct','evaluation',new_id,
          jsonb_build_object('previous_evaluation_id',old_grade.id,'previous_score',old_grade.score,
                             'corrected_score',review.corrected_score));
        UPDATE approvals SET applied_at=clock_timestamp() WHERE id=p_approval_id;
    END IF;

    SELECT jsonb_build_object('decision','correct','approval_id',p_approval_id,
       'evaluation_id',id,'score',score::text,'max_score',max_score::text,'reason',reason)
      INTO p_result FROM evaluations WHERE id=new_id;
END $$;
REVOKE EXECUTE ON PROCEDURE apply_grade_correction(uuid,uuid,uuid,uuid,text,jsonb) FROM PUBLIC;
