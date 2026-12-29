\set ON_ERROR_STOP on
BEGIN READ ONLY;
SELECT r.id,r.dataset_version,r.config->>'evaluation_date' AS original_date,r.config->>'raw_attempts' AS raw_attempts,count(m.id) AS cases,count(m.response) AS responses,count(m.error_message) AS errors
FROM public.evaluation_runs r JOIN public.model_evaluations m ON r.id=m.run_id
WHERE r.dataset_version='aws-saa-generation-60-v20261220' AND r.config->>'import_type'='historical_model_benchmark' GROUP BY r.id;
SELECT m.alias,m.model_id,m.active,count(*) AS cases,count(e.correct) AS mcq_known,count(*) FILTER(WHERE e.correct) AS mcq_correct,count(e.grounded) AS grounding_known,count(*) FILTER(WHERE e.grounded) AS fully_grounded,count(e.error_message) AS errors,round(avg(e.latency_ms),1) AS avg_success_ms
FROM public.model_evaluations e JOIN public.models m ON m.id=e.model_id JOIN public.evaluation_runs r ON r.id=e.run_id
WHERE r.dataset_version='aws-saa-generation-60-v20261220' AND r.config->>'import_type'='historical_model_benchmark' GROUP BY m.alias,m.model_id,m.active ORDER BY m.alias;
SELECT item.key AS original_alias,item.value->>'essay_score' AS essay_score_of_50,item.value->>'grounding_points' AS grounding_points,item.value->>'korean_points' AS korean_points,item.value->>'misleading_count' AS misleading_count,item.value->>'estimated_usd' AS estimated_cost_usd
FROM public.evaluation_runs r CROSS JOIN LATERAL jsonb_each(r.config->'model_summary') AS item WHERE r.dataset_version='aws-saa-generation-60-v20261220' AND r.config->>'import_type'='historical_model_benchmark' ORDER BY item.key;
COMMIT;
