\set ON_ERROR_STOP on
DO $$
BEGIN
 IF current_database()<>'eval_import_test' THEN RAISE EXCEPTION 'Test-only'; END IF;
 IF (SELECT count(*) FROM evaluation_runs)<>1 OR (SELECT count(*) FROM evaluation_questions)<>60 OR (SELECT count(*) FROM model_evaluations)<>480 OR (SELECT count(*) FROM models)<>8 OR (SELECT count(*) FROM models WHERE active)<>2
 OR NOT EXISTS(SELECT 1 FROM models WHERE alias='gpt-6-luna' AND active AND input_per_million=0.10 AND output_per_million=0.50)
 OR NOT EXISTS(SELECT 1 FROM models WHERE alias='gpt-6.2-sol' AND active AND input_per_million=2 AND output_per_million=10)
 OR (SELECT count(*) FROM model_evaluations WHERE correct IS NOT NULL)<>400 OR (SELECT count(*) FROM model_evaluations WHERE correct)<>365
 OR (SELECT count(*) FROM model_evaluations WHERE response IS NOT NULL)<>479 OR (SELECT count(*) FROM model_evaluations WHERE error_message IS NOT NULL)<>1 THEN RAISE EXCEPTION 'Test assertion failed'; END IF;
END $$;
\echo 'PASS: row counts, accuracy, errors, active model settings retained, idempotency'
