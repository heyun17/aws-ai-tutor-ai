\set ON_ERROR_STOP on
\if :{?apply}
\else
\set apply false
\endif
SET client_encoding='UTF8';
BEGIN;
SET LOCAL lock_timeout='5s';
SET LOCAL statement_timeout='120s';
CREATE TEMP TABLE payload(data jsonb NOT NULL) ON COMMIT DROP;
\copy payload FROM 'evaluation_payload.csv' WITH (FORMAT csv, ENCODING 'UTF8')
DO $$
BEGIN
 IF (SELECT count(*) FROM payload)<>1 OR EXISTS(SELECT 1 FROM payload WHERE data->>'format' IS DISTINCT FROM '1' OR data->>'dataset_version' IS DISTINCT FROM 'aws-saa-generation-60-v20261220') THEN RAISE EXCEPTION 'Invalid payload'; END IF;
END $$;
CREATE TEMP TABLE src_models ON COMMIT DROP AS SELECT r.* FROM payload p CROSS JOIN LATERAL jsonb_to_recordset(p.data->'models') AS r(alias text,provider text,model_id text);
CREATE TEMP TABLE src_questions ON COMMIT DROP AS SELECT r.* FROM payload p CROSS JOIN LATERAL jsonb_to_recordset(p.data->'questions') AS r(code text,payload jsonb,expected jsonb,reference_sources jsonb);
CREATE TEMP TABLE src_results ON COMMIT DROP AS SELECT r.* FROM payload p CROSS JOIN LATERAL jsonb_to_recordset(p.data->'results') AS r(alias text,code text,request_id uuid,response text,correct boolean,grounded boolean,blocked boolean,latency_ms int,error_message text);
CREATE TEMP TABLE source_run ON COMMIT DROP AS SELECT (data->>'run_id')::uuid AS id,data->>'prompt_version' AS prompt_version,data->>'dataset_version' AS dataset_version,data->'config' AS config FROM payload;
DO $$
BEGIN
 IF (SELECT count(*) FROM src_models)<>8 OR (SELECT count(DISTINCT alias) FROM src_models)<>8 OR (SELECT count(*) FROM src_questions)<>60 OR (SELECT count(DISTINCT code) FROM src_questions)<>60 OR (SELECT count(*) FROM src_results)<>480 OR (SELECT count(DISTINCT (alias,code)) FROM src_results)<>480 OR (SELECT count(DISTINCT request_id) FROM src_results)<>480 OR (SELECT count(response) FROM src_results)<>479 OR (SELECT count(error_message) FROM src_results)<>1 THEN RAISE EXCEPTION 'Historical evaluation counts invalid'; END IF;
 IF EXISTS(SELECT 1 FROM src_results r LEFT JOIN src_questions q ON q.code=r.code LEFT JOIN src_models m ON m.alias=r.alias WHERE q.code IS NULL OR m.alias IS NULL OR r.blocked IS DISTINCT FROM false OR (r.response IS NULL)<>(r.error_message IS NOT NULL)) THEN RAISE EXCEPTION 'Historical evaluation row invalid'; END IF;
END $$;
LOCK TABLE public.models,public.evaluation_questions,public.evaluation_runs,public.model_evaluations IN SHARE ROW EXCLUSIVE MODE;
-- Do not reactivate models, change prices, update aliases, or write runtime usage.
DO $$
BEGIN
 IF EXISTS(SELECT 1 FROM src_models s JOIN public.models m ON m.alias=s.alias WHERE (m.provider,m.model_id) IS DISTINCT FROM (s.provider,s.model_id)) THEN
  RAISE EXCEPTION 'Existing model alias points to a different model; review required';
 END IF;
END $$;
INSERT INTO public.models(provider,model_id,alias,active)
SELECT s.provider,s.model_id,s.alias,false FROM src_models s
WHERE NOT EXISTS(SELECT 1 FROM public.models m WHERE m.provider=s.provider AND m.model_id=s.model_id);
CREATE TEMP TABLE model_map ON COMMIT DROP AS SELECT s.alias,m.id FROM src_models s JOIN public.models m ON m.provider=s.provider AND m.model_id=s.model_id;
DO $$ BEGIN
 IF (SELECT count(*) FROM model_map)<>8 OR (SELECT count(DISTINCT alias) FROM model_map)<>8 OR (SELECT count(DISTINCT id) FROM model_map)<>8 THEN RAISE EXCEPTION 'Ambiguous historical model mapping'; END IF;
END $$;
-- Immutable historical question snapshots; question_id intentionally NULL.
INSERT INTO public.evaluation_questions(code,payload,expected,reference_sources)
SELECT code,payload,expected,reference_sources FROM src_questions ON CONFLICT(code) DO NOTHING;
DO $$ BEGIN
 IF EXISTS(SELECT 1 FROM src_questions s JOIN public.evaluation_questions q USING(code) WHERE (q.payload,q.expected,q.reference_sources) IS DISTINCT FROM (s.payload,s.expected,s.reference_sources)) THEN RAISE EXCEPTION 'Conflicting historical question snapshot'; END IF;
END $$;
INSERT INTO public.evaluation_runs(id,prompt_version,dataset_version,config,finished_at)
SELECT id,prompt_version,dataset_version,config,clock_timestamp() FROM source_run ON CONFLICT(id) DO NOTHING;
DO $$ BEGIN
 IF EXISTS(SELECT 1 FROM source_run s JOIN public.evaluation_runs r USING(id) WHERE (r.prompt_version,r.dataset_version,r.config) IS DISTINCT FROM (s.prompt_version,s.dataset_version,s.config)) THEN RAISE EXCEPTION 'Conflicting historical run'; END IF;
END $$;
CREATE TEMP TABLE expected_rows ON COMMIT DROP AS
SELECT ru.id AS run_id,m.id AS model_id,q.id AS evaluation_question_id,s.request_id,s.response,s.correct,s.grounded,s.blocked,s.latency_ms,s.error_message
FROM src_results s JOIN model_map m ON m.alias=s.alias JOIN public.evaluation_questions q ON q.code=s.code CROSS JOIN source_run ru;
INSERT INTO public.model_evaluations(run_id,model_id,evaluation_question_id,request_id,response,correct,grounded,blocked,latency_ms,error_message)
SELECT run_id,model_id,evaluation_question_id,request_id,response,correct,grounded,blocked,latency_ms,error_message FROM expected_rows ON CONFLICT DO NOTHING;
-- Exact round-trip equality, including response text and nullable scores. Any discrepancy rolls back.
DO $$
BEGIN
 IF (SELECT count(*) FROM expected_rows)<>480 OR EXISTS(
   (SELECT * FROM expected_rows EXCEPT SELECT r.run_id,r.model_id,r.evaluation_question_id,r.request_id,r.response,r.correct,r.grounded,r.blocked,r.latency_ms,r.error_message FROM public.model_evaluations r JOIN source_run s ON s.id=r.run_id)
   UNION ALL
   (SELECT r.run_id,r.model_id,r.evaluation_question_id,r.request_id,r.response,r.correct,r.grounded,r.blocked,r.latency_ms,r.error_message FROM public.model_evaluations r JOIN source_run s ON s.id=r.run_id EXCEPT SELECT * FROM expected_rows)
 ) THEN RAISE EXCEPTION 'Round-trip mismatch; rollback'; END IF;
END $$;
SELECT s.alias,count(*) AS cases,count(r.response) AS responses,count(r.correct) AS mcq_known,count(*) FILTER(WHERE r.correct) AS mcq_correct,count(r.grounded) AS grounding_known,count(*) FILTER(WHERE r.grounded) AS fully_grounded,count(r.error_message) AS failed,round(avg(r.latency_ms),1) AS avg_success_ms
FROM expected_rows r JOIN model_map s ON s.id=r.model_id GROUP BY s.alias ORDER BY s.alias;
\if :apply
COMMIT;
\echo 'APPLIED: 480 historical model results; rerun is idempotent'
\else
ROLLBACK;
\echo 'DRY RUN: 480 historical model results verified; rolled back'
\endif
