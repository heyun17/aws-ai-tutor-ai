-- Learner tutor calls (including scope classifier, fallback and formative quiz).
-- Use READ COMMITTED and commit before provider I/O. All callers share the user-row lock.
CREATE OR REPLACE PROCEDURE reserve_llm_usage(
    IN p_user_id uuid, IN p_request_id uuid, IN p_thread_id uuid,
    IN p_trace_id text, IN p_call_id text, IN p_model_id uuid,
    IN p_step integer, IN p_input integer, IN p_output integer,
    IN p_prompt_version text, INOUT p_result jsonb
)
LANGUAGE plpgsql SECURITY INVOKER AS $$
DECLARE
    cap numeric; used numeric; estimated_cost numeric; started_at timestamptz; day_start timestamptz; day_end timestamptz;
    max_calls integer := 8; configured_calls jsonb; in_price numeric; out_price numeric; reservation_id uuid; allowed_output integer; available numeric;
BEGIN
    IF p_user_id IS NULL OR p_request_id IS NULL OR p_thread_id IS NULL OR p_model_id IS NULL
       OR NULLIF(btrim(p_call_id),'') IS NULL OR NULLIF(btrim(p_trace_id),'') IS NULL
    THEN RAISE EXCEPTION 'missing trusted request identity' USING ERRCODE='22023'; END IF;
    IF current_setting('transaction_isolation') <> 'read committed' THEN
       RAISE EXCEPTION 'reserve_llm_usage requires READ COMMITTED' USING ERRCODE='25000'; END IF;

    PERFORM id FROM users WHERE id=p_user_id AND is_active FOR UPDATE;
    IF NOT FOUND THEN RAISE EXCEPTION 'unknown or disabled learner' USING ERRCODE='42501'; END IF;
    IF EXISTS(SELECT 1 FROM exam_sessions WHERE user_id=p_user_id
       AND status='open' AND ended_at IS NULL AND (expires_at IS NULL OR expires_at+interval '30 seconds'>clock_timestamp()))
    THEN p_result:=jsonb_build_object('rule','exam'); RETURN; END IF;
    SELECT config->'max_calls' INTO configured_calls FROM harness_rules WHERE code='steps' AND enabled;
    IF jsonb_typeof(configured_calls)='number' AND configured_calls::text ~ '^[1-8]$' THEN
        max_calls:=configured_calls::text::integer;
    END IF;
    IF p_step IS NULL OR p_step NOT BETWEEN 1 AND max_calls THEN
       p_result:=jsonb_build_object('rule','steps'); RETURN; END IF;
    IF p_input IS NULL OR p_output IS NULL OR p_input<1 OR p_output<1 THEN
       p_result:=jsonb_build_object('rule','tokens'); RETURN; END IF;
    IF EXISTS(SELECT 1 FROM llm_usage WHERE call_id=p_call_id) THEN
       p_result:=jsonb_build_object('rule','duplicate'); RETURN; END IF;

    SELECT input_per_million,output_per_million INTO in_price,out_price FROM models
       WHERE id=p_model_id AND active FOR SHARE;
    IF NOT FOUND THEN p_result:=jsonb_build_object('rule','inactive_model'); RETURN; END IF;

    -- Unknown/nonfinite unit prices must never silently become free calls.
    IF in_price IS NULL OR out_price IS NULL OR in_price::text IN ('NaN','Infinity','-Infinity')
       OR out_price::text IN ('NaN','Infinity','-Infinity') OR in_price<0 OR out_price<0 THEN
       p_result:=jsonb_build_object('rule','price_unavailable'); RETURN; END IF;

    SELECT budget_usd INTO cap FROM usage_limits
       WHERE scope='tutor_daily' AND (user_id=p_user_id OR user_id IS NULL)
       AND budget_usd IS NOT NULL ORDER BY user_id NULLS LAST LIMIT 1;
    cap:=COALESCE(cap,0.50);
    IF cap::text IN ('NaN','Infinity','-Infinity') OR cap<0 THEN
       p_result:=jsonb_build_object('rule','price_unavailable'); RETURN; END IF;
    -- Compute the local day after acquiring the admission lock; use the same instant for created_at.
    started_at:=clock_timestamp();
    day_start:=date_trunc('day',started_at,'Asia/Seoul');
    day_end:=(((started_at AT TIME ZONE 'Asia/Seoul')::date+1)::timestamp AT TIME ZONE 'Asia/Seoul');
    IF EXISTS(SELECT 1 FROM llm_usage WHERE user_id=p_user_id AND feature='tutor'
       AND created_at>=day_start AND created_at<day_end
       AND (cost_usd IS NULL OR cost_usd::text IN ('NaN','Infinity','-Infinity'))) THEN
       p_result:=jsonb_build_object('rule','price_unavailable'); RETURN; END IF;
    SELECT COALESCE(sum(cost_usd),0) INTO used
      FROM llm_usage WHERE user_id=p_user_id AND feature='tutor'
      AND created_at>=day_start AND created_at<day_end;
    -- p_output is the provider's native model capacity, not an application quota.
    -- Reserve only what the remaining monetary budget can pay for.
    available:=cap-used-(p_input*in_price)/1000000;
    IF used>=cap OR available<0 THEN
       p_result:=jsonb_build_object('rule','quota','remaining_usd',GREATEST(cap-used,0)); RETURN; END IF;
    allowed_output:=p_output;
    IF out_price>0 THEN
       allowed_output:=LEAST(p_output::numeric,floor(available*1000000/out_price))::integer;
    END IF;
    IF allowed_output<1 THEN
       p_result:=jsonb_build_object('rule','quota','remaining_usd',GREATEST(cap-used,0)); RETURN; END IF;
    estimated_cost:=(p_input*in_price+allowed_output*out_price)/1000000;

    INSERT INTO llm_usage(request_id,user_id,thread_id,trace_id,model_id,call_id,feature,input_tokens,
      output_tokens,input_per_million,output_per_million,cost_usd,estimated,prompt_version,created_at)
    VALUES(p_request_id,p_user_id,p_thread_id,p_trace_id,p_model_id,p_call_id,'tutor',p_input,
      allowed_output,in_price,out_price,estimated_cost,true,p_prompt_version,started_at)
    ON CONFLICT(call_id) DO NOTHING RETURNING id INTO reservation_id;
    IF reservation_id IS NULL THEN
       p_result:=jsonb_build_object('rule','duplicate'); RETURN; END IF;
    p_result:=jsonb_build_object('rule','allow','reservation_id',reservation_id,
      'remaining_usd',cap-used-estimated_cost,'reserved_usd',estimated_cost,
      'max_output_tokens',allowed_output);
END $$;
REVOKE EXECUTE ON PROCEDURE reserve_llm_usage(uuid,uuid,uuid,text,text,uuid,integer,integer,integer,text,jsonb) FROM PUBLIC;
