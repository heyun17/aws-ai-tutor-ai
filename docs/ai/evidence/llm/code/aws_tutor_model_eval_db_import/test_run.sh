#!/bin/sh
set -eu
cd "$(dirname "$0")"
export PGUSER=evaltest PGDATABASE=eval_import_test
psql -X -Atc 'SELECT current_database()' | grep -x eval_import_test >/dev/null
psql -X -f test_schema.sql
psql -X -f import.sql
psql -X -Atc 'SELECT count(*) FROM model_evaluations' | grep -x 0 >/dev/null
echo 'PASS: dry-run leaves no evaluation rows'
psql -X -v apply=true -f import.sql
psql -X -f test_assert.sql
psql -X -v apply=true -f import.sql
psql -X -f test_assert.sql
echo 'PASS: rerun does not duplicate data'
# Deliberately corrupt one historical response in the disposable test database.
psql -X -c "UPDATE model_evaluations SET response='test conflict' WHERE id=(SELECT id FROM model_evaluations WHERE response IS NOT NULL LIMIT 1)"
if psql -X -v apply=true -f import.sql >/tmp/eval_conflict_test.log 2>&1; then
  echo 'FAIL: conflict accepted'; exit 1
fi
grep 'Round-trip mismatch' /tmp/eval_conflict_test.log
psql -X -Atc "SELECT count(*) FROM model_evaluations WHERE response='test conflict'" | grep -x 1 >/dev/null
echo 'PASS: changed existing response rejected without overwriting'
psql -X -f verify.sql
echo 'MODEL EVALUATION IMPORT: ALL DB TESTS PASS (disposable database)'
