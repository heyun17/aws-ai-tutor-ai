# AWS AI Tutor — LangGraph 하네스 1차 통합 검증본

## 2026-12-22 확정 사항

1. 튜터가 항상 문제를 생성하지 않는다. 수강생이 이해도 확인을 요청할 때만 마지막 설명을 바탕으로 문제를 한 개 생성한다.
2. 객관식 4지선다형만 사용하며, 정답과 해설은 제출 전 서버 체크포인트에 보관한다.
3. 제출 뒤에는 정오답과 해설을 제공하고 공식 성적·학습 진도·약점 분석에는 반영하지 않는다.
4. 정식 서술형 채점, 재평가 및 하네스 AI 판정은 GPT-6.2 Sol을 사용한다.
5. 시험 중에는 튜터의 질문, 문제 생성 및 답안 확인을 차단한다.
6. 내부 RAG와 AWS Knowledge MCP에 근거가 없는 일반 IT 질문의 경우 현재 AWS 학습 단원과 관련된 기초 IT 개념만 허용한다. 출처는 제공하지 않고 일반 지식 기반이라는 표시를 반환한다. AWS 고유 설정·제한·요금 등의 미확인 정보와 무관한 질문은 보류한다.

일반 학습 튜터의 기존 모델 라우팅(Luna 기본, 복잡한 질문은 Sol, 검증 실패 시 Sol)을 유지한다. **일반 IT 예외 분기에서도 범위 판정만 Sol에 맡긴 다음 기존 모델 선택 함수와 일반 IT 고난도 키워드(예: 실행 계획, 쿼리 최적화, 격리 수준)를 이용해 답변 모델을 자동 선택한다.** 범위가 부적합하거나 판정이 실패하면 답변 모델을 호출하지 않는다. Luna 출력 형식·출처 표기 검사 실패, 근거 부족 또는 추가 검토 요청 시 Sol을 한 번 호출한다. 이 검사는 실제 사실 정확성을 보증하지 않으므로 실모델 검증이 필요하다.

## 실행

기존 튜터 소스와 로컬 하네스 소스를 복사해 독립적으로 통합했다. 운영 DB나 팀 저장소를 변경하지 않는다.

Windows PowerShell에서 압축 해제 폴더로 이동 후:

    Set-ExecutionPolicy -Scope Process Bypass -Force
    .\run.ps1

Python 3.12 전용 가상환경을 별도로 생성하고 오프라인 회귀·워크플로우·정책 테스트를 실행한다. AI API 및 기존 DB를 호출하지 않는다.

선택적으로 로컬의 UTF8 테스트 전용 DB(lgtest 또는 이름이 _test로 끝나는 DB)를 만들어 LANGGRAPH_TEST_DSN을 PostgreSQL 접속 문자열로 설정한 다음:

    .\run.ps1 -CheckPostgres

테스트는 LangGraph의 내부 체크포인트 테이블과 lg_test_effects 테스트 테이블을 생성한다. 기존 운영 DB나 기존 학습 DB를 대상으로 실행하지 않는다. 접속 정보는 코드에 넣거나 커밋하지 않는다.

## 구성

| 파일 | 역할 |
|---|---|
| tutor.py / integrate.py / learning.py | 기존 LangGraph RAG·MCP 통합, 일반 IT 예외 분기, 상위 그래프 문맥 전달 |
| workflow.py | 상위 학생 대화 그래프, chat / quiz_create / quiz_answer, 시험 및 개인정보 검사, 대화 상태 관리 |
| quiz.py | 문제 생성, 보기 네 개 형식 검증, 정답 숨김 및 결정론적 채점 |
| decisions.py | Sol 서술형 채점·재평가·하네스 AI 판정 JSON 계약 |
| grading_graph.py | 최초 서술형 평가 실행 그래프 |
| hitl.py | 이의신청·오탐 신고의 AI 검토 → interrupt → 권한 검증 resume → 저장 어댑터 호출 |
| service.py | FastAPI 통합용 조립 경계. PostgreSQL 체크포인터, 동일 thread 요청 잠금 |
| harness_backend/ | 기존 하네스 및 DB 사용량 정책 코드 (이식 준비본, 팀 저장소 파일을 덮어쓰지 않음) |

### 실제 팀 API 연동 시 주의

- 서버에서 인증된 user_id, thread_id, unit_id, course_id를 사용한다. owns_thread, exam_active는 서버의 실제 DB 조회 콜백이어야 한다. 클라이언트 값으로 우회하지 않는다.
- 워크플로우의 전체 State나 체크포인트를 응답하지 않고 run_turn이 반환한 공개 result만 응답한다. 정답은 내부에만 저장한다.
- 이해도 문제 요청은 명시적 action=quiz_create로 연결한다. 응답 제출은 action=quiz_answer, quiz_id 및 choice(A~D). 일반 대화와 별도인 공식 성적은 DB에 쓰지 않는다.
- 일반 IT 답변에는 provenance=general_it와 notice를 표시한다. RAG 답변에는 기존 sources를 표시한다.
- 운영에서는 아래 metered_gateway.make_metered_model_call을 service.tutor_service의 model_call에 연결해야 한다. service.tutor_service는 명시적 local 옵션이 없으면 미계량 직접 Gateway 호출을 허용하지 않는다.
- 기존 Postgres 하네스의 기본 수치를 유지하고 3번 저장 프로시저 기반 예약·정산 및 모델 호출 어댑터를 추가했다. 팀 운영 API에 아직 연결하지 않았다.
- 체크포인터는 setup_postgres(dsn)를 마이그레이션 시 한 번 실행한다. 교체 전후 동일 thread UUID를 사용한다. HITL 실행은 대화 thread와 다른 승인 전용 thread를 사용한다.
- hitl.py는 실제 승인·이의신청 DB repository 및 전문 MCP 도구 계약을 연결하기 위한 그래프다. 현재 테스트 repository는 가상 처리와 테스트 DB 효과를 기록하며 실제 성적 변경을 하지 않는다. 프로덕션 세션의 재개 요청을 승인별로 직렬화하고 applied_at/고유 키에 근거한 원자적 멱등성을 구현해야 한다.
- 오탐 확정 시 해당 신고에만 사용할 단일 예외, 개인정보·응답 안전성 검사 재적용, 강사 권한과 감사 로그, 실제 정정 MCP 및 학습자 결과 제공은 후속 통합 작업이다.
- 구조 검증은 생성 문항의 사실 정확성을 보증하지 않는다. 실제 Luna/Sol 모델 출력 품질 검증 및 독립된 하네스 20건 평가가 필요하다.

## 이번 환경에서 검증

실제 LangGraph 1.3.5 및 PostgreSQL 16.2 / UTF8 로컬 DB. 모델 호출은 모의 JSON 응답을 사용했다.

- 기존 모델 선택 7개 경로
- 내부/공식 RAG/외부 MCP 6개 회귀 검사
- 새 그래프 unittest 6개 (일반 IT 모델 선택 및 예외 분기 10개 사례 포함, 이해도 확인 요청/정답 미노출/제출, 일반 IT 예외, Sol 채점, HITL 중단·재개, 시험 경합, 권한 검사 등)
- 기존 하네스 정책 unittest 9개
- PostgreSQL 실제 체크포인트 연결 종료, 새 그래프 생성, 이해도 문제 응답 및 두 HITL 경로 재개. 테스트 DB에서 반복 승인 재개 효과 1건씩 확인.

실제 LLM API, AWS 외부 MCP 실통신, 운영 승인 DB 갱신, 성적 정정 MCP, 파드 교체, 팀 화면 및 API 통합은 이번 검증 범위에서 제외했다.

## 2026-12-22 저장 프로시저 1/3 — 최초 서술형 채점

- `harness_backend/alembic/versions/save_essay_grade.sql`: 실제 PostgreSQL CREATE PROCEDURE. 팀의 공통 스키마 이후 별도 적용할 SQL이며, 기존 마이그레이션 파일을 수정하지 않는다.
- `essay_grade_store.py`: 인증된 학습자·답안 ID로 제출한 서술형과 출제 스냅샷을 로드하고, 기존 LangGraph/Sol 채점을 실행한 후 CALL한다. 운영 ask는 계량된 모델 호출 어댑터를 사용해야 한다.
- `test_essay_procedure.py`: 팀 공통 DDL의 관련 테이블·부분 UNIQUE·채점 검증 트리거를 격리된 임시 스키마에 설치하고 실제 PostgreSQL에서 검사한다. 기존 운영 테이블에는 쓰지 않는다.

프로시저는 답안 행 잠금, 제출 및 종료 확인, 소유자 확인, 모델 ID 검증, 출제 당시 루브릭 기준 코드 및 점수·배점 검증, 총점 재계산, 최초 평가와 상세 평가 저장을 한 트랜잭션에서 처리한다. 중복 호출은 기존 최초 평가를 반환하며 현재 공식 성적을 덮어쓰지 않는다. 이전 저장 성공이 확인된 재요청은 Python에서 AI 호출도 생략한다. 동시에 최초 AI 요청이 여러 건 발생하면 AI 추론 중복 자체는 아직 방지하지 않으며, 저장만 정확히 한 번 수행한다. 재평가 또는 정정 후 공식 점수 조회는 별도 is_current 조회 경로의 책임이다.

프로시저 실행 권한은 PUBLIC에서 회수한다. 운영 적용 시 팀 Alembic의 최신 revision 뒤에 SQL을 배치하고, 마이그레이션 소유자와 실행용 DB 역할을 확인하여 신뢰된 백엔드 역할에 EXECUTE 및 필요한 테이블 접근 권한을 부여한다. DB 모델 설정에서 gpt-6.2-sol의 model_id 또는 alias와 실제 호출 모델을 일치시켜야 한다. 스냅샷은 kind=essay와 rubric 배열(각 code/points/description 등), 제출 답안은 JSON 문자열이어야 한다. 루브릭 사본이 없는 경우 원본 기준으로 대체하지 않고 실패한다. 기존 팀 API의 실제 서술형 발급·제출 연계는 후속 통합 대상이다.

`.\run.ps1 -CheckPostgres`는 기존 체크포인터 검사 및 프로시저 테스트를 모두 실행한다. 실제 모델 API는 사용하지 않는다.

검증: PostgreSQL 16.2 — 8/10점과 상세 3행 저장, 변경된 원본 루브릭 무시, 최초 저장 재실행, 잘못된 기준/배점/총점/모델/소유자/활성 시험 거부, 동시 8건 중 최초 1건 저장, 상세 INSERT 실패 시 평가 전체 롤백, LangGraph→프로시저→DB 및 완료 재호출 모델 생략.

3번 사용량 예약 프로시저는 아래 통합 내용에 포함했다.

## 2026-12-22 저장 프로시저 2/3 — 승인된 성적 정정

- `harness_backend/alembic/versions/apply_grade_correction.sql`: 배정된 활성 강사(roles.name=instructor), 승인/과목/답안/스레드 범위, 종료된 시험 및 기록된 correct 결정을 DB에서 재검증한다. 승인과 답안의 행을 잠그고 기존 공식 평가의 is_current를 해제한 다음 최종 평가, 감사 로그, applied_at을 한 트랜잭션으로 기록한다. 이전 점수와 상세 평가를 덮어쓰지 않는다. 재실행은 저장했던 최종 평가를 반환한다.
- `grade_review_store.py`: HITL 성적 이의신청 전용 실DB repository. 원답안과 출제 당시 루브릭을 읽어 Sol로 재평가하고 recheck/is_current=false와 상세 근거를 기록한다. AI 제안은 공식 점수가 아니다. 강사가 직접 정정 점수/사유를 결정한다. maintain이면 결정/감사 로그/완료만 같은 트랜잭션으로 저장하며 MCP 호출 및 점수 변경은 없다.
- `grade_correction_mcp.py`: MCP SDK 2.4.0의 MCPServer 및 ClientSession을 사용하는 전용 correct_grade 도구. 학습자용 읽기 MCP와 별개이며 백엔드가 인증된 강사·대상 승인·thread·request·trace를 지정해 로컬 stdio로 실행한다. 도구 입력은 일치하는 approval_id만 받는다. 승인 결정을 커밋한 후 도구가 CALL한다. 재개 중 DB 적용 상태를 먼저 조회한다. 프로세스 응답 유실 시 실제 효과는 중복되지 않으며 커밋 확인 후에는 도구를 다시 호출하지 않는다. 실행 전 연결 실패라면 재시도 가능하다.
- `hitl.py`: DB에 저장된 재평가 결과 사용 및 Sol 출력 검사. 기존 가드레일 HITL과 인터페이스 호환.
- `test_grade_correction.py`: 실제 PostgreSQL + LangGraph 체크포인터 + MCP stdio 프로토콜 검증. 기존 테스트와 마찬가지로 격리된 로컬 테스트 DB만 허용한다.

팀 통합 시: FastAPI가 로그인 강사의 ID 및 배정된 approval/thread를 DB에서 조회하고 GradeReviewStore를 생성한다. build(... kind='grade')로 그래프 생성 후 start/resume을 `async with approval_lock(store)`로 감싼다. start는 배정 강사 또는 신뢰된 서버 워커의 작업으로, resume은 실제 강사 세션 인증 뒤에만 호출한다. 저장된 승인 ID에 대한 멱등성은 도구 및 DB에서 강제된다. 모델 ask는 계량된 Sol 호출 어댑터를 전달한다. instructor 선택 이유는 approvals/evaluations에 남기며 audit에는 점수 및 평가 ID만 기록한다. 강사의 정정은 총점 승인 계약이므로 최종 평가 상세 항목을 임의로 생성하지 않고 최초 및 재평가 상세 내역을 보존한다. SQL은 공통 스키마 이후 별도 Alembic revision에 배치하고 PUBLIC 권한 회수와 신뢰된 서비스 DB 역할 EXECUTE 및 테이블 접근 권한을 설정한다.

테스트 결과: 승인 전 제안 9점·공식 8점 유지, 재생성한 체크포인터/그래프로 재개, 실제 MCP를 통해 강사가 지정한 10점 적용, 기존 점수 유지 시 MCP 0회, 권한 불일치·잘못 배정된 관리자 거부, 8건 동시 호출 시 정정/감사 각 1건, 감사 저장 강제 실패 후 원상 롤백, MCP 결과 유실 이후 재개 시 이미 저장된 결과 반환. 1번 프로시저와 기존 체크포인터/오프라인 회귀도 통과.

실제 LLM 응답은 모의 데이터, 팀 FastAPI 라우터·배포·Alembic 적용은 미연결. 오탐 신고의 실DB repository는 이 작업의 범위가 아니다. 기존 학습자용 server.py의 FastMCP 인터페이스와 고정된 MCP 2.x 의존성 사이의 호환성 문제는 별도 통합 작업에서 해결해야 한다. 새 성적 정정 MCP는 2.x로 실제 테스트했다.

## 2026-12-22 저장 프로시저 3/3 — 최종 확정 비용 기반 AI 튜터 사용량 정책

| 항목 | 확정 |
|---|---|
| 학습자별 일일 기본 비용 | USD 0.50, 관리자 DB budget_usd 설정 우선 |
| 일일 토큰 상한 | 없음 (기존 token_limit 값은 이 프로시저에서 무시) |
| 호출당 입력+출력 토큰 합산 상한 | 없음 |
| 모델당 최대 출력 | 플랫폼 고정 상한 없음 (남은 비용과 모델 자체 지원 범위만 적용) |
| 요청당 Luna/Sol 호출 합계 | 8회 (정상 최장 경로 7회) |
| 일일 집계 | Asia/Seoul 00:00부터 다음 자정까지 |
| 학생 질문 수 | 별도 고정 제한 없음 (약 300회는 평균 비용 기반 예상치) |

- `harness_backend/alembic/versions/reserve_llm_usage.sql`: 활성 사용자 행 잠금, 시험 진행 여부, 8회 모델 호출 순번, 양의 토큰 추정값, 활성 모델/단가, 고유 call_id, 한국시간 일일 비용 상한을 검사한다. 단가와 비용은 PostgreSQL numeric으로 계산한다. 학습자별 budget_usd, 공통 budget_usd, 기본 USD 0.50 순으로 적용하며 기존 token_limit은 무시한다. 당일 실제 및 예약 cost_usd를 합산한다. 예상 입력 비용을 뺀 남은 예산으로 지불 가능한 출력 토큰 수를 계산하고, 모델 자체 지원 최대치와 비교하여 더 작은 값을 예약한다. 입력과 최소 1개 출력 토큰도 감당할 수 없다면 AI 호출 전에 차단한다. 단가 또는 당일 비용 누락은 무제한 무료 처리하지 않고 차단 및 관리자 알림. 예약 커밋 후 AI 호출 동안 DB 잠금/연결을 해제한다.
- `harness_backend/app/harness/postgres.py`: 모델 응답 시 같은 사용자 잠금으로 실제 토큰과 예약 당시 단가를 기준으로 비용 및 지연시간을 기록한다. 제공자 비용 확인 불가 시 예상 예약액을 보수적으로 유지한다. 실제 토큰/비용이 예약보다 커도 이미 생성된 안전하고 유효한 답변은 버리지 않고 사용량 차이 관리자 알림을 남긴다. 예산 초과 시 이후 호출을 차단한다. 시험·개인정보·보안 및 응답 형식 검사는 그대로 적용된다.
- `metered_gateway.py`: Luna/Sol마다 비용 예약/정산. 서버의 시스템 메시지, 검색 문맥, 전송 프레이밍 및 사용자 입력 전부를 세는 보수적 토큰 계산 콜백을 필수로 받는다. 플랫폼의 고정 출력 토큰 한도는 없다. 모델 자체의 출력 지원 최대치는 LiteLLM /model/info의 model_info.max_output_tokens에서 조회하거나 실제 제공자 메타데이터를 신뢰된 서버 인자로 전달한다. 메타데이터가 올바르지 않으면 임의의 숫자로 대체하지 않는다. DB가 반환한 남은 비용 기반 출력 가능량을 제공자 요청에 전달한다. 요청 ID와 호출 순번으로 중복을 막는다. 사용자 요청 1건당 새 어댑터를 생성하여 `service.tutor_service(...,model_call=adapter)`에 전달한다. 출력이 length로 끝나도 유효한 JSON 객체라면 후속 형식/안전성 검증을 그대로 적용하고 완성된 답변을 사용한다. 실제 잘린 JSON은 거부된다. 원본 질문 16,000자 입력 검사는 유지하지만 내부 RAG 직렬화 및 모델의 전체 출력에는 그 제한을 적용하지 않는다.
- `workflow.py`: 예산 부족 및 호출 횟수 제한 안내. 정식 채점·HITL 판정·임베딩은 튜터 일일 쿼터를 소비하지 않으며 별도 비용 계측 연동이 필요하다.
- `test_usage_procedure.py`: 실제 PostgreSQL + 모의 HTTP 응답으로 비용 예약, 동시성, 한도/단가 설정, 자정 경계, 정산, 8회 허용/9회 차단, 전체 7회 LangGraph 경로, 고정 상한 없이 4천 토큰을 초과하는 예산 기반 출력 가능량 및 출력 처리 검증.
- `harness_backend/tests/harness/check_pg.py`: 기존 DB 하네스 회귀 검증을 최종 비용 정책으로 변경.
- `harness_backend/app/harness/policy.py`: 초기 단일 프로세스 오프라인 테스트 Budget도 비용 기준 및 8회로 일치. 실제 운영은 PostgreSQL 프로시저만 사용한다.

남은 예산에 맞춰 동적으로 예약하므로 플랫폼 고정 출력 상한은 없다. 예산이 거의 소진된 경우 출력 가능량도 줄어들어 모델 응답이 미완성될 수 있으며, 입력과 최소 출력 비용도 감당하지 못하면 호출 전에 차단한다. 사용량 추정이 실제 공급자 사용량보다 작으면 실제 청구액이 일시적으로 초과될 수 있으며 정산 후 추가 호출을 막는다. 오류·실패에도 공급자가 비용을 청구할 수 있으므로 응답이 반드시 성공한다고 보장하지 않는다. 토큰 추정의 신뢰성은 실제 OpenAI API에서 검증해야 한다. 예산은 학습자 튜터 생성 모델(이해도 확인 문제 포함)의 추정 API 비용이며 전체 인프라/임베딩/정식 채점 비용과 구분한다.

팀 통합 시: 공통 스키마 최신 Alembic revision 후 3개 SQL을 순서대로 적용하고 신뢰된 서비스 DB 역할의 EXECUTE 및 필요 테이블 권한을 부여한다. 모든 튜터 사용량 기록 경로가 동일한 잠금/예약 프로시저를 거쳐야 하며 PostgreSQL READ COMMITTED가 필요하다. Luna/Sol 단가와 실제 모델별 tokenizer를 서버 설정에 연결하고 LiteLLM OpenAI API 및 실제 모델 출력 지원량 메타데이터 조회 경로를 검증한다. 기본값은 SQL에서 USD 0.50이고 DB 관리자 설정이 우선한다. 예전 토큰 상한 행은 비용 칼럼 없이 남아 있어도 제한에 사용하지 않는다.

세 저장 프로시저 로컬 구현 완료. 실제 OpenAI API, 운영 FastAPI 통합, 팀 Alembic 배포 및 운영 DB 권한 설정은 미연결.

## 2026-12-22 — 서술형 이의신청 재평가 MCP·RAG 연결

기존 사전 검증된 문제은행 서술형 10문항 및 고정 루브릭 정책을 유지한다. 실시간 서술형 생성은 구현 범위가 아니다. 완료 단원 기반 문제은행 출제 API는 팀 통합·검증 대기다.

1. `grade_review_mcp.py`: 전용 backend-only stdio MCP의 `read_essay_review`가 배정된 활성 강사, approval_id, thread_id, 과목, 제출 완료 및 시험 종료 조건을 확인한다. 읽기 전용 트랜잭션에서 출제 시점 스냅샷·원답안·최초 평가와 항목별 근거를 조회하여 개인정보 마스킹/가드레일 후 전달한다. 모델은 MCP 호출 대상이나 권한을 선택하지 않는다. 기존 정정 MCP와 분리한다.
2. `grade_review_rag.py`: 문제와 연결된 섹션(`question_contents`)의 현재 ready 처리된 버전의 청크만 선택하며 과목과 임베딩 모델·차원을 검사한다. 기존 Bedrock Cohere 1024차원 임베딩과 동일한 모델을 사용한다. 임베딩 검색어는 문항 및 루브릭 설명으로 제한하여 학습자 답안·성적을 임베딩 서비스에 전송하지 않는다. pgvector 유사도 순으로 섹션별 최고 청크 최대 5개를 검색한다. 매핑이나 자료가 없으면 임의의 외부 지식을 사용하지 않고 재평가 보류한다. 검색 기록은 기존 retrieval_logs에 기록한다.
3. `grade_review_store.py` → `hitl.py` → `decisions.py`: MCP 결과 및 RAG 근거를 Sol에 전달한다. 최초 평가 점수는 참고 정보일 뿐이며 출제 시점 루브릭으로 재평가한다. 항목별 답안 인용의 실제 존재, 검색 청크 ID, 자료 인용의 실제 존재, 항목별 배점/합계 등을 검사한다. 0점 항목에서 인정할 답안 구절이 없는 경우 빈 인용을 허용한다. 근거/출처/인용문은 기존 evaluation_details.evidence 텍스트에 보존하여 DB 스키마 추가 없이 강사가 확인할 수 있게 한다. 검색된 출처가 실제로 인용됐는지와 인용문 동일성은 검사하지만 점수의 의미적 타당성을 보증하지는 않는다.
4. 근거 부족/잘못된 인용/통신 오류로 재평가에 실패하면 AI 제안을 보류하고 강사 승인 대기로 전환한다. 승인 전 공식 점수 유지, 정정/유지 및 중복 방지는 기존 프로시저와 MCP 처리 그대로다. 재평가 성공 시 공식 점수와 별도의 recheck 평가가 저장된다.

테스트: `test_grade_correction.py`가 실제 PostgreSQL·pgvector·stdio MCP·LangGraph Checkpointer에서 정상 재평가, 최초 점수 유지, 출처/근거 저장, 다른 섹션 제외, 잘못된 승인/강사 접근 거부, 가짜 답안/자료 인용과 미검색 출처 거부, RAG 및 MCP 실패 시 보류, 이후 강사 결정과 중복 처리 방지를 검사한다. 모델 답안·임베딩 벡터는 모의 데이터다. 테스트 DB에 `CREATE EXTENSION vector;`를 미리 적용하고, 테스트용 스키마 이외에 운영 데이터를 넣지 않는다. 팀 API·실제 OpenAI Sol 및 Bedrock 임베딩 실통신, 파드 교체 배포 검증, 강사 화면 표시, 서술형 채점 품질의 의미 기반 평가는 후속 단계다.

기존 학습자 MCP의 SDK 호환성 및 운영 FastAPI 연결은 별도 통합 범위다. 이 변경에서는 기존 학습자 MCP 서버 대신 검증된 2.x stdio 패턴의 전용 재평가 읽기 MCP를 사용했다.

## 2026-12-22 하네스 확정 정책 업데이트
정책·구현·미연동 사항의 최신 기준은 HARNESS.md를 참조한다. 이전 절의 16,000자 입력 상한은 제거되었다. runtime_harness, guardrail_store, grade_quality, trace_hooks, 신규 migration 및 평가 초안을 추가했다. 운영 API·실모델 품질 평가는 미완료이다.
