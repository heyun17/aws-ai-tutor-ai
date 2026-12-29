\set ON_ERROR_STOP on

DO $$ BEGIN IF current_database()<>'eval_import_test' THEN RAISE EXCEPTION 'Disposable test DB required'; END IF; END $$;

BEGIN;

CREATE FUNCTION touch_updated_at() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at := clock_timestamp(); RETURN NEW; END $$;

CREATE TABLE questions(id uuid PRIMARY KEY); -- FK stub only, historical question_id is NULL

CREATE TABLE models (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  provider text NOT NULL,
  model_id text NOT NULL,
  alias text NOT NULL UNIQUE,
  input_per_million numeric CHECK(input_per_million>=0),
  output_per_million numeric CHECK(output_per_million>=0),
  dimensions int CHECK(dimensions>0),
  active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER touch BEFORE UPDATE ON models FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

CREATE TABLE evaluation_questions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code text NOT NULL UNIQUE,
  question_id uuid REFERENCES questions(id),
  payload jsonb NOT NULL,
  expected jsonb NOT NULL,
  reference_sources jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER touch BEFORE UPDATE ON evaluation_questions FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

CREATE TABLE evaluation_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  prompt_version text NOT NULL,
  dataset_version text NOT NULL,
  config jsonb NOT NULL,
  finished_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TRIGGER touch BEFORE UPDATE ON evaluation_runs FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

CREATE TABLE model_evaluations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  run_id uuid NOT NULL REFERENCES evaluation_runs(id),
  model_id uuid NOT NULL REFERENCES models(id),
  evaluation_question_id uuid NOT NULL REFERENCES evaluation_questions(id),
  request_id uuid NOT NULL UNIQUE,
  response text,
  correct boolean,
  grounded boolean,
  blocked boolean NOT NULL,
  latency_ms int CHECK(latency_ms>=0),
  error_message text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(run_id,model_id,evaluation_question_id)
);

CREATE TRIGGER touch BEFORE UPDATE ON model_evaluations FOR EACH ROW EXECUTE FUNCTION touch_updated_at();

INSERT INTO models(provider,model_id,alias,input_per_million,output_per_million,active)
VALUES ('openai','gpt-6-luna','gpt-6-luna',0.10,0.50,true),('openai','gpt-6.2-sol','gpt-6.2-sol',2,10,true);

COMMIT;
