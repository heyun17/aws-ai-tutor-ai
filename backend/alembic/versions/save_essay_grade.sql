-- Apply after shared schema. Caller owns the transaction; no internal COMMIT.
-- Only the trusted backend role may CALL this procedure (grant explicitly at deployment).
CREATE OR REPLACE PROCEDURE save_essay_grade(
    IN p_answer_id uuid, IN p_user_id uuid, IN p_model_id uuid,
    IN p_request_id uuid, IN p_prompt_version text, IN p_grade jsonb,
    INOUT p_saved jsonb
)
LANGUAGE plpgsql
SECURITY INVOKER
AS $$
DECLARE
    snap jsonb; cap numeric; rubric jsonb; item jsonb; detail jsonb;
    code text; points numeric; earned numeric; total numeric := 0; possible numeric := 0;
    seen text[] := ARRAY[]::text[]; existing_id uuid;
    v_evaluation_id uuid;
BEGIN
    -- Lock the answer: concurrent saves of this answer serialize.
    SELECT q.snapshot, q.max_score INTO snap, cap
    FROM answers a JOIN exam_questions q ON q.id=a.exam_question_id
    LEFT JOIN exam_sessions x ON x.id=q.exam_session_id
    WHERE a.id=p_answer_id AND q.user_id=p_user_id
      AND a.submitted_at IS NOT NULL AND jsonb_typeof(a.response)='string'
      AND q.snapshot->>'kind'='essay'
      AND (q.exam_session_id IS NULL OR (x.ended_at IS NOT NULL AND x.status<>'open'))
    FOR UPDATE OF a;
    IF NOT FOUND THEN RAISE EXCEPTION 'not an authorized submitted essay' USING ERRCODE='22023'; END IF;

    SELECT e.id INTO existing_id FROM evaluations e
      WHERE e.answer_id=p_answer_id AND e.stage='initial';
    IF existing_id IS NOT NULL THEN
        v_evaluation_id := existing_id;
    ELSE
        IF p_request_id IS NULL OR NULLIF(btrim(p_prompt_version),'') IS NULL OR NOT EXISTS(
          SELECT 1 FROM models m WHERE m.id=p_model_id AND m.active
          AND (m.model_id='gpt-6.2-sol' OR m.alias='gpt-6.2-sol')
        ) THEN RAISE EXCEPTION 'invalid grading model or metadata' USING ERRCODE='22023'; END IF;
        rubric := snap->'rubric';
        IF jsonb_typeof(rubric) IS DISTINCT FROM 'array' THEN
          RAISE EXCEPTION 'missing issue-time rubric' USING ERRCODE='23514';
        END IF;
        IF jsonb_array_length(rubric)=0 THEN RAISE EXCEPTION 'empty rubric' USING ERRCODE='23514'; END IF;
        IF jsonb_typeof(p_grade) IS DISTINCT FROM 'object'
          OR jsonb_typeof(p_grade->'criteria') IS DISTINCT FROM 'array'
          OR p_grade->>'model' IS DISTINCT FROM 'gpt-6.2-sol'
          OR jsonb_typeof(p_grade->'reason') IS DISTINCT FROM 'string'
          OR NULLIF(btrim(p_grade->>'reason'),'') IS NULL
          OR length(p_grade->>'reason')>2000
        THEN RAISE EXCEPTION 'invalid grading payload' USING ERRCODE='23514'; END IF;
        IF jsonb_array_length(p_grade->'criteria')<>jsonb_array_length(rubric) THEN
          RAISE EXCEPTION 'criterion count mismatch' USING ERRCODE='23514';
        END IF;
        FOR item IN SELECT value FROM jsonb_array_elements(rubric) LOOP
            code := item->>'code';
            IF jsonb_typeof(item->'code') IS DISTINCT FROM 'string'
              OR NULLIF(btrim(code),'') IS NULL OR code=ANY(seen)
              OR COALESCE(item->>'points','') !~ '^[0-9]+([.][0-9]+)?$'
            THEN RAISE EXCEPTION 'invalid snapshot criterion' USING ERRCODE='23514'; END IF;
            points := (item->>'points')::numeric;
            IF points<=0 OR points>cap THEN RAISE EXCEPTION 'invalid rubric points' USING ERRCODE='23514'; END IF;
            seen := array_append(seen,code);
            SELECT value INTO detail FROM jsonb_array_elements(p_grade->'criteria')
                WHERE value->>'code'=code;
            IF NOT FOUND OR (SELECT count(*) FROM jsonb_array_elements(p_grade->'criteria') v WHERE v->>'code'=code)<>1
              OR jsonb_typeof(detail->'code') IS DISTINCT FROM 'string'
              OR COALESCE(detail->>'score','') !~ '^[0-9]+([.][0-9]+)?$'
              OR COALESCE(detail->>'points','') !~ '^[0-9]+([.][0-9]+)?$'
              OR jsonb_typeof(detail->'evidence') IS DISTINCT FROM 'string'
              OR NULLIF(btrim(detail->>'evidence'),'') IS NULL OR length(detail->>'evidence')>2000
            THEN RAISE EXCEPTION 'missing or invalid criterion detail' USING ERRCODE='23514'; END IF;
            earned := (detail->>'score')::numeric;
            IF (detail->>'points')::numeric<>points OR earned>points THEN
              RAISE EXCEPTION 'criterion score or points mismatch' USING ERRCODE='23514';
            END IF;
            possible := possible+points; total := total+earned;
        END LOOP;
        IF possible<>cap OR COALESCE(p_grade->>'score','') !~ '^[0-9]+([.][0-9]+)?$'
           OR COALESCE(p_grade->>'max_score','') !~ '^[0-9]+([.][0-9]+)?$' THEN
           RAISE EXCEPTION 'invalid rubric total' USING ERRCODE='23514';
        END IF;
        IF (p_grade->>'score')::numeric<>total OR (p_grade->>'max_score')::numeric<>cap THEN
           RAISE EXCEPTION 'AI total mismatch' USING ERRCODE='23514';
        END IF;
        INSERT INTO evaluations(answer_id,stage,score,max_score,reason,model_id,prompt_version,request_id,is_current)
        VALUES(p_answer_id,'initial',total,cap,p_grade->>'reason',p_model_id,p_prompt_version,p_request_id,true)
        RETURNING id INTO v_evaluation_id;
        INSERT INTO evaluation_details(evaluation_id,criterion_code,points,score,evidence)
        SELECT v_evaluation_id,v->>'code',(v->>'points')::numeric,(v->>'score')::numeric,v->>'evidence'
          FROM jsonb_array_elements(p_grade->'criteria') v;
    END IF;
    -- Return the persisted initial result, never the incoming AI proposal on a retry.
    SELECT jsonb_build_object('status','ok','evaluation_id',e.id,'model','gpt-6.2-sol',
      'score',e.score::text,'max_score',e.max_score::text,'reason',e.reason,
      'criteria',COALESCE((SELECT jsonb_agg(jsonb_build_object(
        'code',d.criterion_code,'points',d.points::text,'score',d.score::text,'evidence',d.evidence)
        ORDER BY d.criterion_code) FROM evaluation_details d WHERE d.evaluation_id=e.id),'[]'::jsonb),
      'replayed',existing_id IS NOT NULL)
      INTO p_saved FROM evaluations e WHERE e.id=v_evaluation_id;
END $$;
REVOKE EXECUTE ON PROCEDURE save_essay_grade(uuid,uuid,uuid,uuid,text,jsonb,jsonb) FROM PUBLIC;
