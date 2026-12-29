# DB 물리 스키마 명세 — v9.4

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.
기준: 기존 인증 마이그레이션 0001_auth / 0002_auth_sessions + 0003_common_schema. 자료 v9.4. 통합 실행 검증 대기. 업무 37개 + 인증 세션 1개.

## roles
권한 종류

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `name` | `varchar(30) NOT NULL UNIQUE` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name varchar(30) NOT NULL UNIQUE,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## users
계정과 권한

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `role_id` | `uuid NOT NULL REFERENCES roles(id)` |
| `email` | `varchar(320) NOT NULL UNIQUE` |
| `display_name` | `varchar(100) NOT NULL` |
| `password_hash` | `text NOT NULL` |
| `is_active` | `boolean NOT NULL DEFAULT true` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  role_id uuid NOT NULL REFERENCES roles(id),
  email varchar(320) NOT NULL UNIQUE,
  display_name varchar(100) NOT NULL,
  password_hash text NOT NULL,
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## auth_sessions
인증 세션 (기존 0002_auth_sessions 유지)

| 컬럼 | SQL 정의 |
|---|---|
| id | uuid PRIMARY KEY |
| user_id | uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE |
| expires_at | timestamptz NOT NULL |
| revoked_at | timestamptz |

기존 인덱스: ix_users_role_id, ix_auth_sessions_user_id. 인증 테이블은 기존 ORM의 수정 시각 정책을 유지한다.

## courses
과목

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `code` | `text NOT NULL UNIQUE` |
| `title` | `text NOT NULL` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code text NOT NULL UNIQUE,
  title text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## course_instructors
과목별 강사 배정

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `course_id` | `uuid NOT NULL REFERENCES courses(id)` |
| `instructor_id` | `uuid NOT NULL REFERENCES users(id)` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  course_id uuid NOT NULL REFERENCES courses(id),
  instructor_id uuid NOT NULL REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(course_id,instructor_id)
```

## units
카테고리 겸 단원 · U01~U05

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `course_id` | `uuid NOT NULL REFERENCES courses(id)` |
| `code` | `text NOT NULL` |
| `title` | `text NOT NULL` |
| `summary` | `text` |
| `sort_order` | `int NOT NULL` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  course_id uuid NOT NULL REFERENCES courses(id),
  code text NOT NULL,
  title text NOT NULL,
  summary text,
  sort_order int NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(course_id,code),
  UNIQUE(course_id,sort_order)
```

## sections
단원 안의 개별 학습 콘텐츠

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `unit_id` | `uuid NOT NULL REFERENCES units(id)` |
| `code` | `text NOT NULL` |
| `title` | `text NOT NULL` |
| `sort_order` | `int NOT NULL` |
| `body_markdown` | `text NOT NULL` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  unit_id uuid NOT NULL REFERENCES units(id),
  code text NOT NULL,
  title text NOT NULL,
  sort_order int NOT NULL,
  body_markdown text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(unit_id,code),
  UNIQUE(unit_id,sort_order),
  UNIQUE(unit_id,id)
```

## learning_progress
학습자별 단원 또는 섹션 최신 진도

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `user_id` | `uuid NOT NULL REFERENCES users(id)` |
| `unit_id` | `uuid NOT NULL REFERENCES units(id)` |
| `section_id` | `uuid` |
| `started_at` | `timestamptz` |
| `completed_at` | `timestamptz` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users(id),
  unit_id uuid NOT NULL REFERENCES units(id),
  section_id uuid,
  started_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(unit_id,section_id) REFERENCES sections(unit_id,id),
  UNIQUE NULLS NOT DISTINCT(user_id,unit_id,section_id)
```

## learning_history
진도별 학습 이력

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `progress_id` | `uuid NOT NULL REFERENCES learning_progress(id)` |
| `event_type` | `text NOT NULL` |
| `occurred_at` | `timestamptz NOT NULL DEFAULT now()` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  progress_id uuid NOT NULL REFERENCES learning_progress(id),
  event_type text NOT NULL,
  occurred_at timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## questions
문제 원본 · 고정 문제와 AI 생성 문제 구분

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `course_id` | `uuid NOT NULL REFERENCES courses(id)` |
| `unit_id` | `uuid REFERENCES units(id)` |
| `code` | `text` |
| `source_type` | `text NOT NULL CHECK(source_type IN ('manual','ai_generated'))` |
| `kind` | `text NOT NULL CHECK(kind IN ('mcq','essay'))` |
| `difficulty` | `text` |
| `stem` | `text NOT NULL` |
| `choices` | `jsonb` |
| `answer_key` | `jsonb` |
| `explanation` | `text` |
| `model_answer` | `text` |
| `max_score` | `numeric CHECK(max_score>0)` |
| `request_id` | `uuid` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  course_id uuid NOT NULL REFERENCES courses(id),
  unit_id uuid REFERENCES units(id),
  code text,
  source_type text NOT NULL CHECK(source_type IN ('manual','ai_generated')),
  kind text NOT NULL CHECK(kind IN ('mcq','essay')),
  difficulty text,
  stem text NOT NULL,
  choices jsonb,
  answer_key jsonb,
  explanation text,
  model_answer text,
  max_score numeric CHECK(max_score>0),
  request_id uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(course_id,code)
```

## question_contents
문제와 학습 섹션의 연결

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `question_id` | `uuid NOT NULL REFERENCES questions(id)` |
| `section_id` | `uuid NOT NULL REFERENCES sections(id)` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  question_id uuid NOT NULL REFERENCES questions(id),
  section_id uuid NOT NULL REFERENCES sections(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(question_id,section_id)
```

## grading_criteria
서술형 원본의 항목별 배점과 인정 기준

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `question_id` | `uuid NOT NULL REFERENCES questions(id)` |
| `code` | `text NOT NULL` |
| `points` | `numeric NOT NULL CHECK(points>0)` |
| `description` | `text NOT NULL` |
| `accepted` | `text` |
| `not_accepted` | `text` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  question_id uuid NOT NULL REFERENCES questions(id),
  code text NOT NULL,
  points numeric NOT NULL CHECK(points>0),
  description text NOT NULL,
  accepted text,
  not_accepted text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(question_id,code)
```

## exam_sessions
응시자별 모의시험 회차

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `user_id` | `uuid NOT NULL REFERENCES users(id)` |
| `course_id` | `uuid NOT NULL REFERENCES courses(id)` |
| `status` | `text NOT NULL` |
| `started_at` | `timestamptz` |
| `ended_at` | `timestamptz` |
| `expires_at` | `timestamptz` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users(id),
  course_id uuid NOT NULL REFERENCES courses(id),
  status text NOT NULL,
  started_at timestamptz,
  ended_at timestamptz,
  expires_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK(ended_at>=started_at),
  UNIQUE(id,user_id)
```

## exam_questions
출제 당시 문제와 루브릭 사본 · 개별 출제는 시험 ID 생략

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `user_id` | `uuid NOT NULL REFERENCES users(id)` |
| `exam_session_id` | `uuid` |
| `question_id` | `uuid NOT NULL REFERENCES questions(id)` |
| `position` | `int` |
| `max_score` | `numeric NOT NULL CHECK(max_score>0)` |
| `snapshot` | `jsonb NOT NULL` |
| `issued_at` | `timestamptz NOT NULL DEFAULT now()` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users(id),
  exam_session_id uuid,
  question_id uuid NOT NULL REFERENCES questions(id),
  position int,
  max_score numeric NOT NULL CHECK(max_score>0),
  snapshot jsonb NOT NULL,
  issued_at timestamptz NOT NULL DEFAULT now(),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(exam_session_id,user_id) REFERENCES exam_sessions(id,user_id),
  UNIQUE(exam_session_id,position),
  CHECK(jsonb_typeof(snapshot)='object' AND snapshot ? 'stem')
```

## answers
출제 건에 제출된 답안 · 점수는 평가 이력에서 조회

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `exam_question_id` | `uuid NOT NULL REFERENCES exam_questions(id)` |
| `response` | `jsonb` |
| `submitted_at` | `timestamptz` |
| `request_id` | `uuid UNIQUE` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  exam_question_id uuid NOT NULL REFERENCES exam_questions(id),
  response jsonb,
  submitted_at timestamptz,
  request_id uuid UNIQUE,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## models
호출 대상과 현재 USD 단가

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `provider` | `text NOT NULL` |
| `model_id` | `text NOT NULL` |
| `alias` | `text NOT NULL UNIQUE` |
| `input_per_million` | `numeric CHECK(input_per_million>=0)` |
| `output_per_million` | `numeric CHECK(output_per_million>=0)` |
| `dimensions` | `int CHECK(dimensions>0)` |
| `active` | `boolean NOT NULL DEFAULT true` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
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
```

## model_settings
기능별 현재 모델과 설정 버전

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `feature` | `text NOT NULL UNIQUE` |
| `model_id` | `uuid NOT NULL REFERENCES models(id)` |
| `version` | `int NOT NULL DEFAULT 1` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  feature text NOT NULL UNIQUE,
  model_id uuid NOT NULL REFERENCES models(id),
  version int NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## usage_limits
학습자별 상한 또는 공통 예산

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `user_id` | `uuid REFERENCES users(id)` |
| `scope` | `text NOT NULL` |
| `token_limit` | `bigint CHECK(token_limit>=0)` |
| `budget_usd` | `numeric CHECK(budget_usd>=0)` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid REFERENCES users(id),
  scope text NOT NULL,
  token_limit bigint CHECK(token_limit>=0),
  budget_usd numeric CHECK(budget_usd>=0),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE NULLS NOT DISTINCT(user_id,scope),
  CHECK(token_limit IS NOT NULL OR budget_usd IS NOT NULL)
```

## documents
단원별 S3 원본과 처리 상태

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `unit_id` | `uuid NOT NULL REFERENCES units(id)` |
| `code` | `text NOT NULL UNIQUE` |
| `version` | `int NOT NULL CHECK(version>0)` |
| `title` | `text NOT NULL` |
| `object_key` | `text NOT NULL` |
| `source_url` | `text` |
| `status` | `text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','processing','ready','failed'))` |
| `error_message` | `text` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  unit_id uuid NOT NULL REFERENCES units(id),
  code text NOT NULL UNIQUE,
  version int NOT NULL CHECK(version>0),
  title text NOT NULL,
  object_key text NOT NULL,
  source_url text,
  status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','processing','ready','failed')),
  error_message text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(unit_id),
  UNIQUE(id,unit_id,version)
```

## document_chunks
문서 전체 기준 0부터 번호 지정 · 섹션 코드와 벡터 저장

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `document_id` | `uuid NOT NULL` |
| `unit_id` | `uuid NOT NULL REFERENCES units(id)` |
| `version` | `int NOT NULL` |
| `chunk_index` | `int NOT NULL CHECK(chunk_index>=0)` |
| `section_code` | `text` |
| `body` | `text NOT NULL` |
| `source` | `text NOT NULL` |
| `page_no` | `int` |
| `model_id` | `uuid NOT NULL REFERENCES models(id)` |
| `embedding` | `vector NOT NULL` |
| `dimensions` | `int GENERATED ALWAYS AS (vector_dims(embedding)) STORED` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  document_id uuid NOT NULL,
  unit_id uuid NOT NULL REFERENCES units(id),
  version int NOT NULL,
  chunk_index int NOT NULL CHECK(chunk_index>=0),
  section_code text,
  body text NOT NULL,
  source text NOT NULL,
  page_no int,
  model_id uuid NOT NULL REFERENCES models(id),
  embedding vector NOT NULL,
  dimensions int GENERATED ALWAYS AS (vector_dims(embedding)) STORED,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(document_id,version,chunk_index),
  FOREIGN KEY(document_id,unit_id,version) REFERENCES documents(id,unit_id,version),
  FOREIGN KEY(unit_id,section_code) REFERENCES sections(unit_id,code)
```

## chat_sessions
대화 단위 · id를 LangGraph thread_id로 사용

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `user_id` | `uuid NOT NULL REFERENCES users(id)` |
| `unit_id` | `uuid NOT NULL REFERENCES units(id)` |
| `section_id` | `uuid` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users(id),
  unit_id uuid NOT NULL REFERENCES units(id),
  section_id uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(unit_id,section_id) REFERENCES sections(unit_id,id)
```

## chat_messages
마스킹한 대화와 출처 및 그림 정보

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `thread_id` | `uuid NOT NULL REFERENCES chat_sessions(id)` |
| `request_id` | `uuid NOT NULL` |
| `trace_id` | `text NOT NULL` |
| `exam_session_id` | `uuid REFERENCES exam_sessions(id)` |
| `speaker` | `text NOT NULL` |
| `body` | `text NOT NULL` |
| `sources` | `jsonb` |
| `diagram` | `jsonb` |
| `blocked` | `boolean NOT NULL DEFAULT false` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  thread_id uuid NOT NULL REFERENCES chat_sessions(id),
  request_id uuid NOT NULL,
  trace_id text NOT NULL,
  exam_session_id uuid REFERENCES exam_sessions(id),
  speaker text NOT NULL,
  body text NOT NULL,
  sources jsonb,
  diagram jsonb,
  blocked boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## message_feedback
선택 기능용 답변 평가 저장 구조

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `message_id` | `uuid NOT NULL REFERENCES chat_messages(id)` |
| `user_id` | `uuid NOT NULL REFERENCES users(id)` |
| `positive` | `boolean NOT NULL` |
| `reason` | `text` |
| `comment_text` | `text` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  message_id uuid NOT NULL REFERENCES chat_messages(id),
  user_id uuid NOT NULL REFERENCES users(id),
  positive boolean NOT NULL,
  reason text,
  comment_text text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(message_id,user_id)
```

## retrieval_logs
검색 후보별 순위와 실제 사용 여부 · 재처리 시 출처 사본 유지

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `request_id` | `uuid NOT NULL` |
| `search_id` | `uuid NOT NULL` |
| `message_id` | `uuid REFERENCES chat_messages(id)` |
| `chunk_id` | `uuid REFERENCES document_chunks(id) ON DELETE SET NULL` |
| `source_snapshot` | `jsonb NOT NULL` |
| `similarity` | `double precision` |
| `rank_no` | `int NOT NULL CHECK(rank_no>0)` |
| `used` | `boolean NOT NULL` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id uuid NOT NULL,
  search_id uuid NOT NULL,
  message_id uuid REFERENCES chat_messages(id),
  chunk_id uuid REFERENCES document_chunks(id) ON DELETE SET NULL,
  source_snapshot jsonb NOT NULL,
  similarity double precision,
  rank_no int NOT NULL CHECK(rank_no>0),
  used boolean NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(search_id,rank_no)
```

## harness_rules
하네스 규칙과 활성 버전

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `code` | `text NOT NULL UNIQUE` |
| `reason` | `text NOT NULL` |
| `config` | `jsonb NOT NULL` |
| `enabled` | `boolean NOT NULL DEFAULT true` |
| `version` | `int NOT NULL DEFAULT 1` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code text NOT NULL UNIQUE,
  reason text NOT NULL,
  config jsonb NOT NULL,
  enabled boolean NOT NULL DEFAULT true,
  version int NOT NULL DEFAULT 1,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## harness_events
규칙 적용 내역과 AI 1차 판정 · 테스트 정답 별도 관리

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `request_id` | `uuid NOT NULL` |
| `trace_id` | `text NOT NULL` |
| `user_id` | `uuid REFERENCES users(id)` |
| `thread_id` | `uuid` |
| `exam_session_id` | `uuid REFERENCES exam_sessions(id)` |
| `rule_id` | `uuid REFERENCES harness_rules(id)` |
| `rule_version` | `int` |
| `stage` | `text NOT NULL` |
| `blocked` | `boolean NOT NULL` |
| `masked_input` | `text` |
| `ai_verdict` | `text CHECK(ai_verdict IN ('violation','false_positive','defer'))` |
| `ai_reason` | `text` |
| `test_case_code` | `text` |
| `expected_label` | `text` |
| `admin_alert` | `boolean NOT NULL DEFAULT false` |
| `approval_id` | `uuid` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id uuid NOT NULL,
  trace_id text NOT NULL,
  user_id uuid REFERENCES users(id),
  thread_id uuid,
  exam_session_id uuid REFERENCES exam_sessions(id),
  rule_id uuid REFERENCES harness_rules(id),
  rule_version int,
  stage text NOT NULL,
  blocked boolean NOT NULL,
  masked_input text,
  ai_verdict text CHECK(ai_verdict IN ('violation','false_positive','defer')),
  ai_reason text,
  test_case_code text,
  expected_label text,
  admin_alert boolean NOT NULL DEFAULT false,
  approval_id uuid,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK(expected_label IS NULL OR test_case_code IS NOT NULL)
```

## appeals
성적 이의신청 또는 차단 신고

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `user_id` | `uuid NOT NULL REFERENCES users(id)` |
| `course_id` | `uuid NOT NULL REFERENCES courses(id)` |
| `answer_id` | `uuid REFERENCES answers(id)` |
| `event_id` | `uuid REFERENCES harness_events(id)` |
| `reason` | `text NOT NULL` |
| `request_id` | `uuid NOT NULL UNIQUE` |
| `trace_id` | `text NOT NULL` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users(id),
  course_id uuid NOT NULL REFERENCES courses(id),
  answer_id uuid REFERENCES answers(id),
  event_id uuid REFERENCES harness_events(id),
  reason text NOT NULL,
  request_id uuid NOT NULL UNIQUE,
  trace_id text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK(num_nonnulls(answer_id,event_id)=1),
  UNIQUE(id,course_id)
```

## approvals
배정 강사의 최종 결정 · id가 재개 및 중복 방지 키

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `appeal_id` | `uuid NOT NULL UNIQUE` |
| `course_id` | `uuid NOT NULL` |
| `instructor_id` | `uuid NOT NULL` |
| `thread_id` | `uuid NOT NULL` |
| `decision` | `text CHECK(decision IN ('correct','maintain','proper','improper'))` |
| `reason` | `text` |
| `corrected_score` | `numeric CHECK(corrected_score>=0)` |
| `decided_at` | `timestamptz` |
| `applied_at` | `timestamptz` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  appeal_id uuid NOT NULL UNIQUE,
  course_id uuid NOT NULL,
  instructor_id uuid NOT NULL,
  thread_id uuid NOT NULL,
  decision text CHECK(decision IN ('correct','maintain','proper','improper')),
  reason text,
  corrected_score numeric CHECK(corrected_score>=0),
  decided_at timestamptz,
  applied_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(appeal_id,course_id) REFERENCES appeals(id,course_id),
  FOREIGN KEY(course_id,instructor_id) REFERENCES course_instructors(course_id,instructor_id),
  CHECK((decision IS NULL AND decided_at IS NULL AND applied_at IS NULL) OR (decision IS NOT NULL AND decided_at IS NOT NULL AND NULLIF(btrim(reason),'') IS NOT NULL)),
  CHECK((decision IS NOT DISTINCT FROM 'correct')=(corrected_score IS NOT NULL))
```

## evaluations
단계별 채점 이력 · 재평가는 승인 전까지 공식 점수에서 제외

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `answer_id` | `uuid NOT NULL REFERENCES answers(id)` |
| `stage` | `text NOT NULL CHECK(stage IN ('initial','recheck','final'))` |
| `approval_id` | `uuid REFERENCES approvals(id)` |
| `score` | `numeric NOT NULL` |
| `max_score` | `numeric NOT NULL CHECK(max_score>0)` |
| `reason` | `text` |
| `model_id` | `uuid REFERENCES models(id)` |
| `prompt_version` | `text` |
| `request_id` | `uuid` |
| `is_current` | `boolean NOT NULL DEFAULT false` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  answer_id uuid NOT NULL REFERENCES answers(id),
  stage text NOT NULL CHECK(stage IN ('initial','recheck','final')),
  approval_id uuid REFERENCES approvals(id),
  score numeric NOT NULL,
  max_score numeric NOT NULL CHECK(max_score>0),
  reason text,
  model_id uuid REFERENCES models(id),
  prompt_version text,
  request_id uuid,
  is_current boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK(score BETWEEN 0 AND max_score),
  CHECK(stage <> 'recheck' OR NOT is_current),
  CHECK(stage <> 'final' OR approval_id IS NOT NULL),
  UNIQUE(approval_id,stage)
```

## evaluation_details
채점 회차별 항목 점수와 근거 · 기준 코드는 출제 사본 기준

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `evaluation_id` | `uuid NOT NULL REFERENCES evaluations(id)` |
| `criterion_code` | `text NOT NULL` |
| `points` | `numeric NOT NULL CHECK(points>0)` |
| `score` | `numeric NOT NULL` |
| `evidence` | `text NOT NULL` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  evaluation_id uuid NOT NULL REFERENCES evaluations(id),
  criterion_code text NOT NULL,
  points numeric NOT NULL CHECK(points>0),
  score numeric NOT NULL,
  evidence text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(evaluation_id,criterion_code),
  CHECK(score BETWEEN 0 AND points)
```

## llm_usage
호출별 토큰과 단가 사본 · 비용 단위 USD

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `request_id` | `uuid NOT NULL` |
| `trace_id` | `text NOT NULL` |
| `user_id` | `uuid REFERENCES users(id)` |
| `thread_id` | `uuid` |
| `exam_session_id` | `uuid REFERENCES exam_sessions(id)` |
| `approval_id` | `uuid REFERENCES approvals(id)` |
| `model_id` | `uuid NOT NULL REFERENCES models(id)` |
| `call_id` | `text NOT NULL UNIQUE` |
| `feature` | `text NOT NULL` |
| `input_tokens` | `int NOT NULL CHECK(input_tokens>=0)` |
| `output_tokens` | `int NOT NULL CHECK(output_tokens>=0)` |
| `input_per_million` | `numeric CHECK(input_per_million>=0)` |
| `output_per_million` | `numeric CHECK(output_per_million>=0)` |
| `cost_usd` | `numeric CHECK(cost_usd>=0)` |
| `estimated` | `boolean NOT NULL` |
| `latency_ms` | `int CHECK(latency_ms>=0)` |
| `prompt_version` | `text` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id uuid NOT NULL,
  trace_id text NOT NULL,
  user_id uuid REFERENCES users(id),
  thread_id uuid,
  exam_session_id uuid REFERENCES exam_sessions(id),
  approval_id uuid REFERENCES approvals(id),
  model_id uuid NOT NULL REFERENCES models(id),
  call_id text NOT NULL UNIQUE,
  feature text NOT NULL,
  input_tokens int NOT NULL CHECK(input_tokens>=0),
  output_tokens int NOT NULL CHECK(output_tokens>=0),
  input_per_million numeric CHECK(input_per_million>=0),
  output_per_million numeric CHECK(output_per_million>=0),
  cost_usd numeric CHECK(cost_usd>=0),
  estimated boolean NOT NULL,
  latency_ms int CHECK(latency_ms>=0),
  prompt_version text,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## evaluation_questions
모델 비교용 고정 평가 문항 · 운영 채점과 분리

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `code` | `text NOT NULL UNIQUE` |
| `question_id` | `uuid REFERENCES questions(id)` |
| `payload` | `jsonb NOT NULL` |
| `expected` | `jsonb NOT NULL` |
| `reference_sources` | `jsonb` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  code text NOT NULL UNIQUE,
  question_id uuid REFERENCES questions(id),
  payload jsonb NOT NULL,
  expected jsonb NOT NULL,
  reference_sources jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## evaluation_runs
평가 실행 회차와 프롬프트 및 데이터 버전

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `prompt_version` | `text NOT NULL` |
| `dataset_version` | `text NOT NULL` |
| `config` | `jsonb NOT NULL` |
| `finished_at` | `timestamptz` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  prompt_version text NOT NULL,
  dataset_version text NOT NULL,
  config jsonb NOT NULL,
  finished_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## model_evaluations
실행별 모델별 문항 결과 · 한 요청이 여러 호출을 포함할 수 있음

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `run_id` | `uuid NOT NULL REFERENCES evaluation_runs(id)` |
| `model_id` | `uuid NOT NULL REFERENCES models(id)` |
| `evaluation_question_id` | `uuid NOT NULL REFERENCES evaluation_questions(id)` |
| `request_id` | `uuid NOT NULL UNIQUE` |
| `response` | `text` |
| `correct` | `boolean` |
| `grounded` | `boolean` |
| `blocked` | `boolean NOT NULL` |
| `latency_ms` | `int CHECK(latency_ms>=0)` |
| `error_message` | `text` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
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
```

## audit_logs
운영 변경 감사 이력 · 민감정보 제외

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `request_id` | `uuid NOT NULL` |
| `trace_id` | `text NOT NULL` |
| `user_id` | `uuid REFERENCES users(id)` |
| `thread_id` | `uuid` |
| `exam_session_id` | `uuid REFERENCES exam_sessions(id)` |
| `approval_id` | `uuid REFERENCES approvals(id)` |
| `action` | `text NOT NULL` |
| `entity_type` | `text NOT NULL` |
| `entity_id` | `uuid` |
| `changes` | `jsonb` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  request_id uuid NOT NULL,
  trace_id text NOT NULL,
  user_id uuid REFERENCES users(id),
  thread_id uuid,
  exam_session_id uuid REFERENCES exam_sessions(id),
  approval_id uuid REFERENCES approvals(id),
  action text NOT NULL,
  entity_type text NOT NULL,
  entity_id uuid,
  changes jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## vision_status
진행 중인 시험의 최신 수신값 · 종료 시 삭제

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `exam_session_id` | `uuid NOT NULL REFERENCES exam_sessions(id)` |
| `state` | `text NOT NULL` |
| `screen_received_at` | `timestamptz` |
| `vision_received_at` | `timestamptz` |
| `model_version` | `text` |
| `fps` | `real CHECK(fps>=0)` |
| `last_inference_at` | `timestamptz` |
| `sent_at` | `timestamptz` |
| `confidence` | `real CHECK(confidence BETWEEN 0 AND 1)` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  exam_session_id uuid NOT NULL REFERENCES exam_sessions(id),
  state text NOT NULL,
  screen_received_at timestamptz,
  vision_received_at timestamptz,
  model_version text,
  fps real CHECK(fps>=0),
  last_inference_at timestamptz,
  sent_at timestamptz,
  confidence real CHECK(confidence BETWEEN 0 AND 1),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(exam_session_id)
```

## vision_events
응시 중 상태 변화 및 종료 후 7일 이내 기술 장애 원본

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `exam_session_id` | `uuid NOT NULL REFERENCES exam_sessions(id)` |
| `state` | `text NOT NULL CHECK(state IN ('present','away','camera_error','inference_error','disconnected','ended'))` |
| `model_version` | `text NOT NULL` |
| `fps` | `real CHECK(fps>=0)` |
| `last_inference_at` | `timestamptz` |
| `sent_at` | `timestamptz` |
| `confidence` | `real CHECK(confidence BETWEEN 0 AND 1)` |
| `occurred_at` | `timestamptz NOT NULL` |
| `expires_at` | `timestamptz` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  exam_session_id uuid NOT NULL REFERENCES exam_sessions(id),
  state text NOT NULL CHECK(state IN ('present','away','camera_error','inference_error','disconnected','ended')),
  model_version text NOT NULL,
  fps real CHECK(fps>=0),
  last_inference_at timestamptz,
  sent_at timestamptz,
  confidence real CHECK(confidence BETWEEN 0 AND 1),
  occurred_at timestamptz NOT NULL,
  expires_at timestamptz,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
```

## vision_daily_stats
종료일 기준 과목·모델·상태별 집계 · 개인 및 세션 키 없음

| 컬럼 | SQL 정의 |
|---|---|
| `id` | `uuid PRIMARY KEY DEFAULT gen_random_uuid()` |
| `day` | `date NOT NULL` |
| `course_id` | `uuid NOT NULL REFERENCES courses(id)` |
| `model_version` | `text NOT NULL` |
| `state` | `text NOT NULL` |
| `event_count` | `bigint NOT NULL CHECK(event_count>=0)` |
| `created_at` | `timestamptz NOT NULL DEFAULT now()` |
| `updated_at` | `timestamptz NOT NULL DEFAULT now()` |

```sql
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  day date NOT NULL,
  course_id uuid NOT NULL REFERENCES courses(id),
  model_version text NOT NULL,
  state text NOT NULL,
  event_count bigint NOT NULL CHECK(event_count>=0),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(day,course_id,model_version,state)
```

## 인덱스 및 트리거
```sql
CREATE UNIQUE INDEX single_current_grade ON evaluations(answer_id) WHERE is_current;
CREATE UNIQUE INDEX single_initial_grade ON evaluations(answer_id) WHERE stage='initial';
CREATE INDEX progress_history ON learning_history(progress_id,occurred_at);
CREATE INDEX by_section ON question_contents(section_id);
CREATE INDEX by_learner ON exam_sessions(user_id,started_at);
CREATE INDEX chat_order ON chat_messages(thread_id,created_at);
CREATE INDEX chat_owner ON chat_sessions(user_id,unit_id);
CREATE INDEX search_request ON retrieval_logs(request_id);
CREATE INDEX harness_trace ON harness_events(trace_id);
CREATE INDEX pending_reviews ON approvals(instructor_id,course_id) WHERE decision IS NULL;
CREATE INDEX request_cost ON llm_usage(request_id);
CREATE INDEX learner_cost ON llm_usage(user_id,created_at);
CREATE INDEX audit_time ON audit_logs(created_at);
CREATE INDEX vision_time ON vision_events(exam_session_id,occurred_at);
CREATE INDEX vision_expiration ON vision_events(expires_at) WHERE expires_at IS NOT NULL;
CREATE INDEX submitted_answers ON answers(exam_question_id);
CREATE INDEX grades ON evaluations(answer_id,created_at);
CREATE INDEX learner_issues ON appeals(user_id,created_at);

-- 종료 처리는 시험 제출 트랜잭션에서 처음 ended_at을 기록할 때 한 번 수행
CREATE FUNCTION finish_vision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF OLD.ended_at IS NOT NULL THEN
   IF NEW.ended_at IS DISTINCT FROM OLD.ended_at THEN RAISE EXCEPTION 'exam already closed'; END IF;
   RETURN NEW;
 END IF;
 IF NEW.ended_at IS NULL THEN RETURN NEW; END IF;
 INSERT INTO vision_daily_stats(day,course_id,model_version,state,event_count)
 SELECT (NEW.ended_at AT TIME ZONE 'Asia/Seoul')::date,NEW.course_id,model_version,state,count(*)
 FROM vision_events WHERE exam_session_id=NEW.id GROUP BY model_version,state ORDER BY model_version,state
 ON CONFLICT(day,course_id,model_version,state) DO UPDATE
 SET event_count=vision_daily_stats.event_count+EXCLUDED.event_count;
 DELETE FROM vision_status WHERE exam_session_id=NEW.id;
 DELETE FROM vision_events WHERE exam_session_id=NEW.id AND state IN ('present','away','ended');
 UPDATE vision_events SET expires_at=NEW.ended_at+interval '168 hours' WHERE exam_session_id=NEW.id;
 RETURN NEW;
END $$;
CREATE TRIGGER vision_close AFTER UPDATE OF ended_at ON exam_sessions
FOR EACH ROW EXECUTE FUNCTION finish_vision();
CREATE FUNCTION check_exam_open() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 PERFORM id FROM exam_sessions WHERE id=NEW.exam_session_id AND ended_at IS NULL FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'no open exam'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER open_event BEFORE INSERT ON vision_events FOR EACH ROW EXECUTE FUNCTION check_exam_open();
CREATE TRIGGER open_status BEFORE INSERT OR UPDATE ON vision_status FOR EACH ROW EXECUTE FUNCTION check_exam_open();
CREATE FUNCTION purge_vision() RETURNS void LANGUAGE plpgsql AS $$
BEGIN
 DELETE FROM vision_events WHERE expires_at<=now();
 DELETE FROM vision_daily_stats WHERE day <= (now() AT TIME ZONE 'Asia/Seoul')::date-90;
END $$;
CREATE FUNCTION validate_grade() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NOT EXISTS(SELECT 1 FROM answers a JOIN exam_questions q ON q.id=a.exam_question_id
 WHERE a.id=NEW.answer_id AND q.max_score=NEW.max_score) THEN
 RAISE EXCEPTION 'issued points mismatch' USING ERRCODE='23514'; END IF;
 IF NEW.approval_id IS NOT NULL AND NOT EXISTS(
 SELECT 1 FROM approvals p JOIN appeals a ON p.appeal_id=a.id
 WHERE p.id=NEW.approval_id AND a.answer_id=NEW.answer_id
 AND (NEW.stage<>'final' OR p.decision='maintain' OR (p.decision='correct' AND p.corrected_score=NEW.score)))
 THEN RAISE EXCEPTION 'invalid review' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER grade_guard BEFORE INSERT OR UPDATE ON evaluations FOR EACH ROW EXECUTE FUNCTION validate_grade();
CREATE FUNCTION validate_decision() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE cap numeric;
BEGIN
 IF TG_OP='UPDATE' AND OLD.decision IS NOT NULL AND
 (NEW.decision,NEW.reason,NEW.corrected_score,NEW.decided_at,NEW.appeal_id,NEW.instructor_id,NEW.thread_id)
 IS DISTINCT FROM (OLD.decision,OLD.reason,OLD.corrected_score,OLD.decided_at,OLD.appeal_id,OLD.instructor_id,OLD.thread_id)
 THEN RAISE EXCEPTION 'decision already recorded'; END IF;
 IF NEW.decision IS NULL THEN RETURN NEW; END IF;
 SELECT q.max_score INTO cap FROM appeals a JOIN answers b ON b.id=a.answer_id JOIN exam_questions q ON q.id=b.exam_question_id WHERE a.id=NEW.appeal_id;
 IF (cap IS NULL AND NEW.decision NOT IN ('proper','improper')) OR
 (cap IS NOT NULL AND NEW.decision NOT IN ('correct','maintain')) OR NEW.corrected_score>cap
 THEN RAISE EXCEPTION 'invalid decision' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER decision_guard BEFORE INSERT OR UPDATE ON approvals FOR EACH ROW EXECUTE FUNCTION validate_decision();
COMMIT;

```