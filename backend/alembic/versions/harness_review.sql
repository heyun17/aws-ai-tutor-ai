-- Apply after common schema; standalone migration, not yet team's Alembic revision.
ALTER TABLE harness_events ADD COLUMN IF NOT EXISTS rule_code text;
ALTER TABLE harness_events ADD COLUMN IF NOT EXISTS course_id uuid REFERENCES courses(id);
CREATE UNIQUE INDEX IF NOT EXISTS guardrail_one_appeal ON appeals(event_id) WHERE event_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS guardrail_replays (
 approval_id uuid PRIMARY KEY REFERENCES approvals(id),
 status text NOT NULL CHECK(status IN ('pending','running','completed','failed','non_replayable')),
 claimed_at timestamptz, result jsonb, finished_at timestamptz
);
CREATE INDEX IF NOT EXISTS guardrail_repeat_idx ON harness_events(rule_code,created_at) WHERE approval_id IS NOT NULL;
INSERT INTO harness_rules(code,reason,config) VALUES
 ('injection','프롬프트 인젝션', '{}'),('answer_request','단원 문제 정답 요청', '{}'),
 ('learning_scope','학습 범위 이탈', '{}'),('unsafe_output','응답 안전성', '{}'),
 ('steps','요청 최대 호출 횟수','{"max_calls":8}'),('private_output','개인정보 응답', '{}'),('secret','자격 증명', '{}'),('exam','모의시험', '{}')
 ON CONFLICT(code) DO NOTHING;
