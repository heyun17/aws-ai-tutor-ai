AWS Tutor — historical LLM model evaluation DB import
2026-12-23

Source: actual benchmark results December 20, 8 models x 60 questions.
Source 487 requests (479 successes, 8 failed attempts); collapse to 480 final
cases: 479 responses and one final failure. Seven retry records are retained.
No additional model calls. All original responses (as text), 60 question/context
snapshots, originally published row ratings, original usage and attempt metadata
are preserved. Checks verified 8/8 model accuracy, essay, grounding, Korean
quality, misleading count against published metrics.

Schema: models, evaluation_questions, evaluation_runs, model_evaluations.
Historical models with no exact existing provider/model ID get inactive entries
only. Existing aliases, prices, model settings, active flags and runtime usage
are not changed. Existing alias conflict/ambiguous model ID fails safely.
Evaluation run ID and generated request IDs are deterministic import IDs, NOT
original trace IDs; exact original evaluation date in config, DB timestamps are
import times. Historical question snapshots use named codes, question_id NULL.
correct: objective answer correctness only; essays NULL (rubric scores
preserved in config). grounded: score==2, not the original weighted score.
Failed case has NULL latency/grounding/response, exact failed attempt times in
config. blocked=false because this benchmark did not test harness decisions.
The original 20 AWS official example keys were provisional, not certified.
Original score details, model prices and token usage preserved in run.config
without inserting artificial llm_usage records. Dashboard's existing endpoint
shows binary accuracy/grounding + average successful latency; richer metrics are
in run.config and verify.sql (not currently returned by overview API).

[Local disposable DB test, run from extracted folder in PowerShell]
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString("N")
docker run --rm -d --name aws-tutor-eval-import-test -e POSTGRES_USER=evaltest -e POSTGRES_PASSWORD -e POSTGRES_DB=eval_import_test pgvector/pgvector:pg16
docker exec aws-tutor-eval-import-test pg_isready -U evaltest -d eval_import_test
docker cp . aws-tutor-eval-import-test:/tmp/eval_import
docker exec aws-tutor-eval-import-test sh /tmp/eval_import/test_run.sh
After confirming output, docker stop aws-tutor-eval-import-test.
Test DB contains only temporary historical data, not local learner/RAG DB.
Includes intentional conflict test in disposable DB. Do not run test_run.sh or
test_schema.sql against RDS. If rerunning, recreate disposable container.

[Production handoff — authorized RDS operator only]
Transfer evaluation_payload.csv, import.sql, verify.sql, README.txt.
Run psql from the directory holding these files with the established secure
RDS connection and authorized role. Verify the CSV SHA256 before importing.
1. psql -X -f import.sql                     (dry-run, ROLLBACK)
2. psql -X -v apply=true -f import.sql        (apply and commit)
3. psql -X -f verify.sql                     (read-only verify)
Re-running #2 with unchanged data is safe. Any mismatched existing row rolls back.
Do not write to real student scoring, inference billing or change model runtime
settings. No FastAPI image rebuild is needed for the data import itself.
SQL must pass the disposable local test before RDS import.

Payload SHA256: 6953ebc5e985f296aac4f7706f3a80734f7f38609e2a95f08a60341d2dc326c8
