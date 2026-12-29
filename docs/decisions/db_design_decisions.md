# AWS Tutor — DB 설계 결정 기록

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.

- 작성일: 2026-12-18 | 작성자: 박혜윤 | 상태: v1.0 (작성자 승인)
- 기준: 12/18 원본 대화 기록, 팀 공통 개발·연동 명세서, v9.3 `01_schema.sql`, ORM v1 검토 보고서

## 1. 설계 범위와 확정 과정

공통 LMS, AI 튜터, RAG, 서술형 채점, HITL, 하네스, 모델 평가, YOLO 운영 데이터를 하나의 PostgreSQL 16 DB에서 관리한다. 기존 공통 명세의 23개 논리 테이블은 초기 범위이며, 물리 설계 과정에서 37개로 구체화했다. 30개 수준으로 통합하거나 피드백을 제외한 36개로 축소하는 대안도 검토했으나, 기능별 조회 목적과 무결성 및 이력 관리 요구를 고려하여 채택하지 않았다. 12:25:32에 37개 목록을 확정했다. 테이블 수 자체보다 실제 조회 패턴, 제약조건 및 구현 공수를 관리한다.

| 영역 | 테이블 | 수 |
|---|---|---:|
| 계정 | users, roles, course_instructors | 3 |
| 콘텐츠 | courses, units, sections | 3 |
| 학습 | learning_progress, learning_history | 2 |
| 문제 | questions, question_contents, grading_criteria | 3 |
| 시험 | exam_sessions, exam_questions, answers | 3 |
| 모델 설정 | models, model_settings, usage_limits | 3 |
| RAG | documents, document_chunks, retrieval_logs | 3 |
| 대화 | chat_sessions, chat_messages, message_feedback | 3 |
| 하네스 | harness_rules, harness_events | 2 |
| HITL | appeals, approvals | 2 |
| 채점 | evaluations, evaluation_details | 2 |
| 비용 | llm_usage | 1 |
| 모델 평가 | evaluation_questions, evaluation_runs, model_evaluations | 3 |
| 감사 | audit_logs | 1 |
| YOLO | vision_status, vision_events, vision_daily_stats | 3 |
| 합계 | LMS 14개, AI·운영 23개 | 37 |

LangGraph 체크포인터 및 Alembic 내부 관리 테이블은 업무 테이블 수에 포함하지 않는다.

## 2. 채택한 구조와 근거

| 결정 | 채택 구조 및 이유 | 대안·주의점 |
|---|---|---|
| 학습 계층 | courses → units → sections, 1:N. 단원 5개와 콘텐츠 50개를 구분한다. | 카테고리 문자열 반복 저장 대신 FK 사용. |
| 진도와 이력 | learning_progress는 현재 상태, learning_history는 발생 이력. 단원 및 콘텐츠 진도 중복을 제한한다. | 이력만으로 매번 현재 상태를 재계산하지 않는다. |
| 대화 | chat_sessions와 chat_messages 분리, 단원 및 선택적 콘텐츠 참조. | 메시지 단위 출처와 추적 ID 관리. |
| 문제 출처 | questions.source_type으로 manual/ai_generated 구분, kind로 mcq/essay 구분. | 생성 문제 재사용 정책은 확정하지 않는다. |
| 문제 범위 | question_contents로 문제와 콘텐츠 N:M 연결. | 여러 AWS 서비스를 묻는 문제를 단일 콘텐츠에 강제 귀속하지 않는다. |
| 시험 스냅샷 | exam_questions.snapshot에 출제 당시 문제와 루브릭 보존. | 원본 문제 수정으로 과거 시험 기준이 바뀌지 않도록 한다. 스냅샷 생성은 서비스 책임. |
| 채점 이력 | evaluations에 최초·재평가·최종 평가를 분리하고 현재 평가 및 최초 평가의 중복을 부분 UNIQUE로 제한. | 기존 점수를 덮어쓰지 않는다. |
| 루브릭 | grading_criteria와 evaluation_details 분리. 항목별 배점·득점·근거 기록. | 항목별 콘텐츠 직접 FK는 현 DDL에 없다. 루브릭 합계 및 일치 여부는 서비스에서 검증. |
| RAG | documents와 document_chunks 분리, 문서·버전·청크 번호 중복 제한. retrieval_logs에 검색 후보, 순위, 유사도, 사용 여부 및 출처 사본 기록. | 청크 재처리 시에도 출처 사본 유지. |
| 하네스 | harness_rules와 harness_events 분리. 검색 품질 로그와 정책 위반·차단·판정 이벤트는 별개로 관리. | retrieval_logs를 harness_events JSONB에 통합하는 대안은 관리 목적이 달라 기각. |
| 비용 | llm_usage에 호출 ID, 토큰, 호출 당시 단가, USD 비용, 지연시간 기록. | 가격 변경으로 과거 비용이 달라지지 않도록 한다. 미확인 비용을 0으로 간주하지 않는다. |
| 모델 평가 | 평가 문항, 실행 회차, 문항별 결과 분리. | 동일 조건 재평가 및 모델별 비교 가능. |
| 승인 | appeals와 approvals 분리, 강사 결정과 적용 이력 관리. | DB 제약만으로 전체 HITL 멱등성이 보장되지 않으므로 서비스 트랜잭션 필요. |
| YOLO | 최신 상태, 상태 변화 이력, 비식별 일별 집계 분리. | 고빈도 heartbeat를 장기 이력과 혼합하지 않는다. |

## 3. 메시지 피드백 유지 결정

필수 요구사항이 아닌 단순 만족도 기능이라는 이유로 제외를 검토했으나, 사용자 피드백을 답변 품질 개선 및 모델 비교에 활용할 수 있다는 의견에 따라 유지했다. 현재 DDL은 메시지별 사용자 평가(positive), 사유, 의견을 저장하며 사용자·메시지 조합의 중복을 제한한다.

부정 피드백 → RAG 재검색/답변 재생성 → 품질 측정은 논의된 활용안이다. 하네스는 재생성 과정에도 정책을 적용하는 통제 계층이며, 품질 개선 자체는 LangGraph 워크플로우의 역할이다. 일반 답변 피드백과 차단 오탐 신고(HITL)는 구분한다. 재생성 메시지 연결 컬럼(regenerated_message_id)은 현재 DDL에 없으며 UI, 재생성 정책, 평가 지표 반영은 구현 확정 사항이 아니다.

## 4. YOLO 데이터 보존 정책

원본 대화에서 C안(자리 비움 즉시 식별 정보 제거, 기술 장애 7일, 비식별 운영 통계 90일)을 선택했다. 실제 DDL은 시험 종료 시 상태별 이벤트 수를 과목·모델·상태별로 집계하고 vision_status 및 present/away/ended 이벤트를 삭제한다. 나머지 이벤트에는 종료 후 168시간 만료 시각을 부여한다. purge_vision()은 만료 이벤트와 서울 날짜 기준 90일 경과 집계를 삭제한다. 집계에는 사용자·시험 세션 키가 없다. 영상·이미지 저장을 전제로 하지 않는다. 삭제 함수의 주기적 실행은 아직 구현되지 않았다.

## 5. 데이터 및 서비스 기획 경계

v9.3 학습용 문제는 단원별 객관식 50개와 모의고사 객관식 30개이며, 콘텐츠 연결은 158개다. 모델 비교용은 모의고사 30개와 별도 서술형 10개로 구성한다. 서술형 10개는 학습자 문제은행에 적재하지 않는다. AI 생성 서술형을 저장할 구조는 마련했지만 실시간 신규 생성 자체가 강사 지침에 명시된 필수 요건으로 확인된 것은 아니다.

11:57:38 사용자 지시에 따라 맞춤 출제 비율(취약 50/최근 30/복습 20), 취약도 가중치, 제출 및 통계 갱신 정책, 확신 없음 버튼과 관련 컬럼, 확신 없는 정답 50% 반영은 DB 확정 결정에서 제외했다. 서비스 기획 담당자와 별도 협의할 사항이며 현 스키마의 확정 정책으로 해석하지 않는다.

## 6. 물리 설계 및 후속 검토

UUID, timestamptz, JSONB, 복합 FK, CHECK, 부분 인덱스 및 PostgreSQL 트리거를 사용한다. ORM은 기존 DDL을 변경하지 않고 반영하며 초기 Alembic은 원본 SQL을 실행해 함수와 트리거를 보존한다. 파괴적 초기 downgrade는 비활성화했다. 관계 탐색용 relationship()은 아직 없다.

후속 확인: 임베딩 모델·차원과 벡터 인덱스, 문서 버전 교체 트랜잭션, 답안 중복 제출, 루브릭 일치와 점수 합계, 기존 점수 유지, 승인 적용 및 예외 재생성의 원자적 멱등성, API/MCP 권한 검증, 상태값 검증, YOLO 만료 스케줄. 37개 테이블 확정은 이 기능들의 구현 완료를 뜻하지 않는다.
