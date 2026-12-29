# OpenTelemetry 기반 AI 실행 추적 및 관측성 설계

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.

- 프로젝트: AWS AI Tutor
- 담당: 박혜윤
- 개발일: 2026-12-23
- 기술: OpenTelemetry, LangGraph, FastAPI, Prometheus, OTLP
- 팀 PR: #80

## 1. 구현 배경 및 목적

AI 튜터는 학습 범위 판정, RAG 검색, 임베딩, 모델 호출, MCP 도구 조회 및 출력 하네스 등 여러 단계를 실행한다. API 전체 응답시간만으로는 지연·오류 발생 지점을 파악하기 어려워 OpenTelemetry 기반 실행 추적을 도입하였다.

- 요청별 실행 경로 및 LangGraph 노드별 처리시간
- 모델 호출, 임베딩·RAG·MCP 과정
- 하네스 판정 및 차단, 서술형 평가 및 HITL 승인 추적
- 민감정보 없는 운영 메타데이터 수집

## 2. 관측성 아키텍처

```mermaid
flowchart TD
 A[FastAPI AI 요청 / Trace ID] --> B[OpenTelemetry SDK]
 B --> C[LangGraph · RAG · LLM · MCP · 하네스 · HITL 계측]
 C --> D[BatchSpanProcessor]
 D --> E[Console Exporter / Pod stdout]
 D --> F[OTLP HTTP Exporter / 중앙 수집기]
```

기존 PostgreSQL 요청 추적 기록과 Prometheus 카운터를 유지하고 AI 백엔드 Span 계측을 추가하였다. 운영 Console 활성화는 담당자 보고로 확인하였고 OTLP HTTP는 로컬 전송 검증까지 완료하였다. 중앙 수집기와 시각화는 별도 인프라 작업이다.

## 3. Trace 및 Span 설계

```mermaid
flowchart TD
 A[ai.request] --> B[harness.scope_classifier]
 A --> C[harness.scope_before_rag]
 A --> D[graph.*]
 D --> E[rag.embed]
 D --> F[rag.search]
 D --> G[model.call]
 D --> H[mcp.call]
 A --> I[harness.judge]
```

주요 경로를 단순화한 예시이며 실제 Span의 중첩 관계는 분기에 따라 달라진다.

| Span | 추적 대상 |
|---|---|
| ai.request | AI 요청 실행 범위 |
| graph.* | LangGraph 노드 |
| rag.embed | 임베딩 호출 |
| rag.search | 자체 콘텐츠 벡터 검색 |
| rag.official_search | 내부 공식 문서 검색 |
| rag.review_search | 이의신청 재평가 검색 |
| model.call | 모델 호출·실행시간 |
| mcp.call | 자체 MCP 도구 호출 |
| harness.scope_classifier | 경량 범위 분류기 |
| harness.scope_before_rag | 검색 전 범위 판정 |
| harness.judge | 하네스 의미 판정 |
| harness.block | 정책 위반 차단 |
| harness.false_positive | 확정된 오탐 |

계측은 기존 함수와 노드를 감싸며 서비스 호출 및 반환값을 변경하지 않는다.

## 4. 요청 식별자 통합

기존 UUID Trace ID를 OTel의 128비트 Trace ID에 연결한다. 예: afc93848-663a-467d-bdca-bf66b9cc0ba7 → afc93848663a467dbdcabf66b9cc0ba7. 동일 식별자를 기준으로 관리자 모델 호출·하네스 기록과 Span을 연결할 수 있도록 설계했다.

| 식별자 | 역할 |
|---|---|
| request_id | 개별 요청 |
| trace_id | 전체 추적 |
| thread_id | 학습자 대화 상태 |
| user_id | 내부 사용자 |
| approval_id | 강사 승인 |
| exam_session_id | 시험 상태 관련 추적 |

해당 값이 전달되었으며 유효한 비영(非零) UUID일 때만 기록한다. ContextVar로 비동기·중첩 실행의 요청별 컨텍스트를 유지하고 동일 Trace의 중복 루트 생성을 방지한다.

## 5. 민감정보 보호

| 수집 허용 | 수집 제외 |
|---|---|
| 요청 식별자·Span명·실행시간·오류 상태 | 학습자 질문·AI 답변·프롬프트 원문 |
| 모델·규칙·task·tool·version·decision 등 고정 메타데이터 | 개인정보 원문·키·인증 토큰·예외 전문 |

고정 속성 allowlist와 문자열 형식 검사를 사용한다. 예외 발생 시 ERROR 상태를 기록하며 인자·반환값·예외 원문은 Span에 저장하지 않는다. 사용자 UUID도 내부 사용자를 연결할 수 있으므로 익명 데이터가 아니다. 관측 저장소 접근 권한 및 보존 정책은 별도 필요하다.

## 6. Exporter 전환 및 장애 격리

| 모드 | 기능 |
|---|---|
| none | 기본값, 추적 비활성 |
| console | 표준 출력으로 Span 기록 |
| otlp | HTTP/protobuf Trace 전송 |

| 환경변수 | 역할 |
|---|---|
| OTEL_TRACES_EXPORTER | 모드 |
| OTEL_SERVICE_NAME | 서비스 식별 |
| OTEL_EXPORTER_OTLP_ENDPOINT | 수집기 주소 |
| OTEL_EXPORTER_OTLP_TRACES_ENDPOINT | Trace 전용 주소 |

첫 AI 요청에서 초기화하고 BatchSpanProcessor로 전송한다. 잘못된 설정 및 초기화 실패 시 추적을 비활성화하고 서비스 처리를 유지한다. Exporter 초기화 실패 때문에 LLM/DB 작업을 재실행하지 않는다. 운영 설정 Console, 중앙 수집은 로컬 OTLP 전송 검증까지이다.

## 7. 기존 관측 기능과의 관계

| 구성 | 역할 |
|---|---|
| PostgreSQL | 요청별 모델 사용량·비용·하네스·감사 기록 |
| Prometheus | 차단·오탐·모델 사용량 등 집계 |
| OpenTelemetry | 요청 내부 경로·단계별 시간 |
| Grafana | 수집 지표 시각화 |

본인 구현 하네스 카운터: tutor_harness_blocks_total, tutor_harness_false_positives_total. 모델 사용량·토큰·비용의 별도 Prometheus 집계 모듈과 운영 시각화·배포는 팀원 기여이며 개인 성과로 포함하지 않는다.

## 8. 실제 OpenTelemetry SDK 검증

2026-12-23 실제 SDK 및 Exporter 로컬 테스트: **4/4 통과**.

| 테스트 | 결과 |
|---|---|
| Console | Span 생성·출력 PASS |
| Disabled | 비활성 상태 정상 PASS |
| Invalid configuration | 안전한 설정 오류 처리 PASS |
| OTLP | 실제 로컬 HTTP 전송·수신 PASS |

세부 확인: API UUID와 OTel Trace ID 일치, 루트 및 하위 Span 생성, 비동기 부모·자식 관계, 중복 루트 방지, 요청·사용자·승인 ID 전달, 질문·본문·프롬프트 제외, ERROR 상태 및 예외 원문 미기록, /v1/traces 수신. 이는 4개 테스트 함수 내부 검사이며 추가 건수로 중복 집계하지 않는다.

```text
test_console ... ok
test_disabled ... ok
test_invalid_config ... ok
test_otlp ... ok
Ran 4 tests in 0.799s
OK
```

외부 LLM·Bedrock·API 키 없이 실제 SDK와 로컬 HTTP 수신기로 검증하였다. 0.799초는 테스트 전체 실행시간이지 서비스 계측 오버헤드가 아니다. 2026-12-28 문서 작성 시 환경에 SDK가 설치되지 않아 재실행하지 않고 당시 터미널 기록을 사용했다.

## 9. 운영 요청 추적 및 지연시간 분석

2026-12-23 운영 SQL 연습문제 생성 요청 “RDS에 넣을 SQL 관련 문제 하나 내줘. 쉬운 걸로.” 정상 생성 후 관리자 Trace 조회.

| 모델 | 기록 지연시간 |
|---|---:|
| Sol ① | 1,976ms |
| Luna | 3,130ms |
| Sol ② | 3,863ms |
| Sol ③ | 1,603ms |
| 합계 | 10,572ms |

Sol 3회 합계 7,442ms(70.4%), Luna 1회 3,130ms(29.6%). 하네스 이벤트 8건(입력 허용 4, 출력 허용 4). Sol 호출 목적 및 중복 여부를 우선 분석할 필요가 있다.

이 자료는 PostgreSQL 기반 관리자 요청 추적 기록이다. 운영 OTel Span을 통해 병목을 확정한 결과가 아니며 모델 호출 시간 합계와 API 전체 wall-clock 응답시간은 다르다. Sol 세부 판정별 소요시간과 호출 관계는 별도 검증 필요하다. 같은 운영 요청은 [튜터 워크플로우](tutor_workflow_design.md)에도 기록되어 있다.

## 10. 운영 배포 및 검증 상태

| 항목 | 상태 |
|---|---|
| SDK·LangGraph·AI 작업 계측 | 완료 |
| 로컬 Console·OTLP·민감정보 검증 | 완료 |
| PR #80 | 머지 |
| 운영 FastAPI 최신 이미지 | 반영 완료 |
| 운영 Console 모드 | 담당자 활성화 보고 |
| 관리자 요청 Trace 기록 | 확인 완료 |
| API Pod OTel Span 출력 | 미확인 |
| 중앙 Trace 저장소·시각화 | 별도 구성 필요 |
| 정상 처리 단계별 병목 | 미실시 |

12월 24일 API Pod 최근 로그 조회에서는 healthz, readyz, metrics 요청만 확인하였다. 실제 AI 요청의 OTel Span은 확보하지 못했다. FastAPI 내부 계측으로 LiteLLM·Bedrock·RDS 등 자체 서버 측 Span을 포함하는 완전한 서비스 간 분산 추적은 아니다.

## 11. 구현 성과 및 향후 개선

- AI 실행 단계별 계측 및 기존 UUID 통합
- 비동기·중첩 추적 컨텍스트 및 민감정보 보호
- Console 및 OTLP Exporter, 실제 SDK 4/4
- 운영 DB 추적 기록을 통한 모델 호출 지연 분석

| 개선 | 목적 |
|---|---|
| OTel Collector 및 Trace 저장소 | 중앙 관리 |
| Grafana Tempo 또는 Jaeger | 경로·지연 시각화 |
| LangSmith | LLM 및 그래프 평가·추적 |
| Sol 호출 역할 분석 | 중복 판정·호출 감소 |
| 프롬프트·RAG 캐싱 | 비용·지연 감소 |
| p50/p95/p99 측정 | 성능 기준 확보 |
| 계측 전후 비교 | 관측 기능 오버헤드 측정 |

향후 개선 과제이며 구현 성과에는 포함하지 않는다.

## 12. 구현 및 검증 자료

| 파일 | 역할 |
|---|---|
| [trace_hooks.py](../../backend/app/ai/engine/trace_hooks.py) | 컨텍스트·SDK·Exporter·Span |
| [workflow.py](../../backend/app/ai/engine/workflow.py) | LangGraph 노드 |
| [retrieval.py](../../backend/app/ai/engine/retrieval.py) | 임베딩·검색 |
| [integrate.py](../../backend/app/ai/engine/integrate.py) | 공식 문서 검색 |
| [metered_gateway.py](../../backend/app/ai/engine/metered_gateway.py) | 모델 호출 |
| [runtime_harness.py](../../backend/app/ai/engine/runtime_harness.py) | 하네스 판정 |
| [learning.py](../../backend/app/ai/engine/learning.py) | MCP |
| [grade_review_rag.py](../../backend/app/ai/engine/grade_review_rag.py) | 재평가 검색 |
| [essay_api.py](../../backend/app/ai/essay_api.py) | 서술형 평가 |
| [appeal_api.py](../../backend/app/ai/appeal_api.py) | 성적 이의 |
| [guardrail_appeal_api.py](../../backend/app/ai/guardrail_appeal_api.py) | 오탐 신고 |
| [verify_otel.py](../../backend/tests/ai/verify_otel.py) | SDK 검증 |

[기존 OpenTelemetry 기술 문서](opentelemetry.md) · [실행 근거 발췌](evidence/otel/README.md). 소스 및 테스트가 저장소에 포함되어 있으므로 중복 ZIP은 보관하지 않는다.
