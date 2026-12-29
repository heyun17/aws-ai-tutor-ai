# AI 실행 추적 — OpenTelemetry

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.
- 작성일: 2026-12-23
- 담당: AI 백엔드
- 상태: 로컬 SDK 검증 완료, 운영 FastAPI 반영 및 Console exporter 활성화 확인; Pod 로그 기반 Span 검증 대기

## 1. 도입 목적

LangGraph 기반 AI 서비스는 하나의 학습자 요청을 처리하는 과정에서 RAG 검색, 임베딩 생성, LLM 호출, MCP 도구 호출, 하네스 판정 및 HITL 등 여러 실행 단계를 거친다.

각 실행 단계의 처리 시간과 오류 발생 지점을 파악하고, AI 워크플로우의 실행 경로를 분석하기 위해 OpenTelemetry 기반 계측을 구현하였다.

구현 범위는 AI 백엔드 내부의 Span 생성, 요청 식별자 연결, SDK 및 Exporter 연동, 로컬 전송 검증으로 한정한다. 운영 모니터링 인프라 구축 및 대시보드 시각화는 별도 담당 영역이다.

## 2. 추적 구조 및 계측 대상

기존 Prometheus 차단·오탐 카운터 및 API 계약은 유지한다. 다음 그림은 일반 학습 질문의 실행 추적 예시이며 실제 Span의 부모·자식 관계는 분기에 따라 달라진다.

```mermaid
flowchart TD
    A[ai.request] --> B[harness.scope_classifier]
    A --> C[graph.*]
    C --> D[rag.embed]
    C --> E[rag.search]
    C --> F[model.call]
    C --> G[mcp.call]
    A --> H[harness.judge]
```

- ai.request: 요청 전체 AI 처리 단계. API에서 발급한 UUID trace_id를 실제 OTel trace ID(하이픈 없는 32자리 hex)로 사용.
- graph.*: LangGraph 노드 실행(기존 hook 유지).
- rag.embed / rag.search / rag.official_search / rag.review_search: 임베딩, 내부 검색, 공식 문서 검색, 이의신청 검색.
- model.call / mcp.call: 모델 호출, 도구 호출; 기존 튜터 호출에 더해 Sol 최초 채점·재평가 호출 측정.
- harness.judge / harness.scope_classifier / harness.scope_before_rag / harness.block / harness.false_positive: 기존 하네스 관련 hook.
- request_id, trace_id, thread_id, user_id, approval_id, exam_session_id는 해당 값이 전달될 때 UUID 형식으로 기록. 학습 기능이 시험 중 차단되는 경우 시험 ID를 새로 조회하거나 생성하지 않음.
- ID는 내부 접근통제된 관측 저장소에서만 이용. 질문, 답변, 프롬프트, 원문 예외 메시지, 토큰 및 키를 span에 넣지 않음. 고정 코드 메타데이터만 허용.
- 기존 Prometheus 카운터와 API 계약 유지. FastAPI 내부 계측이며 LiteLLM/Bedrock/RDS 자체의 서버 span까지 수집하는 것은 아님.

## 3. 운영 환경에서 설정할 값 (인프라 담당 협의)
기본값 OTEL_TRACES_EXPORTER=none: 비활성, 기존 서비스 유지.
초기 점검: OTEL_TRACES_EXPORTER=console, OTEL_SERVICE_NAME=aws-tutor-api. Pod stdout에서 span 확인.
중앙 수집: OTEL_TRACES_EXPORTER=otlp,
OTEL_EXPORTER_OTLP_ENDPOINT=http://<실제 승인된 수집기>:4318,
OTEL_SERVICE_NAME=aws-tutor-api.
HTTP/protobuf exporter가 /v1/traces를 사용. 실제 수집기 주소는 인프라 담당자 확인 후 설정하며, 기존 Prometheus만으로 trace 조회 UI가 제공되지는 않음. 필요 시 별도 trace backend 및 Grafana datasource 구성. 배치 전송이며 exporter의 장애가 외부 AI 호출이나 DB 트랜잭션 재시도를 일으키지 않음. 잘못된 초기 설정은 로그 남기고 추적 비활성화. 운영 접근 제어와 로그 보존 정책은 인프라 담당 결정.
SDK 및 exporter가 포함된 FastAPI 최신 이미지 롤아웃을 2026-12-23 담당자 메시지로 확인했다. 운영 환경 변수는 Console 모드 활성화가 보고되었으며, 실제 Pod stdout에서 Span 출력 확인은 별도 수행해야 한다.

## 4. 검증
- 로컬: 변경 Python 파일 컴파일, SDK 없음/비활성 상태 및 잘못된 모드 검증 완료.
- 실제 SDK: PowerShell에서 requirements-test.txt 설치 후 verify_otel.py 실행. Console span, UUID 일치, 중첩/비동기 부모 관계, 예외 원문 미기록, OTLP loopback 수신을 포함한 실제 SDK 검증 4/4 통과(console, disabled, invalid config, otlp). API key, Bedrock, 실제 LLM 불필요.
- 운영: 정상 학습 질문의 ai.request → 하네스 → RAG → 모델 → 응답 trace 확인; 차단 질문은 harness.block 확인; 임베딩 오류 발생 시 rag.embed ERROR 여부 확인; 승인 요청의 approval_id 확인. Console 모드 운영 활성화는 보고되었으나 Pod stdout에서 실제 Span 수집 여부는 아직 확인하지 않음.

| 테스트 | 검증 내용 | 결과 |
|---|---|---|
| Console | Span 생성 및 출력 | 통과 |
| Disabled | 비활성 상태에서 기존 서비스 유지 | 통과 |
| Invalid configuration | 잘못된 설정의 안전한 처리 | 통과 |
| OTLP | 로컬 HTTP 수집 엔드포인트 전송 | 통과 |
| 합계 | 실제 SDK 검증 | 4/4 |

## 5. 업무 범위 및 남은 검증

| 항목 | 담당 및 상태 |
|---|---|
| AI 백엔드 Span 계측 및 SDK·Exporter 연결 | 혜윤, 구현 완료 |
| 실제 SDK 로컬 테스트 및 OTLP 전송 | 혜윤, 검증 완료 |
| 운영 FastAPI 이미지 반영 | 완료 (2026-12-23 담당자 보고) |
| 운영 Console exporter 활성화 | 완료 보고, Pod stdout 확인 대기 |
| API Pod 로그에서 실제 Span 확인 | 인프라 담당자 협조 필요 |
| OTLP 수집기·Trace 저장소 구축 | 별도 구성 여부 확인 필요 |
| Grafana Trace 데이터 소스 연결 및 시각화 | 별도 구성 여부 확인 필요 |
| 운영 Trace 및 HITL 실행 추적 | 검증 대기 |

LiteLLM, Bedrock, RDS 자체 서버 측 Span 수집과 프론트, IaC, Helm 설정은 구현 범위에 포함하지 않는다.


## 6. 2026-12-23 운영 Trace 점검 기록

관리자 모델 비교·트레이스 화면에서 SQL 주제 지정 문제 생성 요청의 Trace ID `afc93848-663a-467d-bdca-bf66b9cc0ba7`를 조회했다.

- DB 모델 호출 기록: 4건 (Sol 3회, Luna 1회)
- 기록된 모델 지연시간: 합계 10,572ms
- 하네스 이벤트: 8건 (input.allow 4건, output.allow 4건)
- 모델 호출별 지연시간: Sol 1,976ms / Luna 3,130ms / Sol 3,863ms / Sol 1,603ms

관리자 조회 화면의 모델 호출 기록과 하네스 이벤트는 DB에 저장된 운영 기록이다. 이 자료만으로 각 Sol 호출의 세부 판정 단계나 개별 OpenTelemetry Span의 부모·자식 관계를 확정할 수 없다. Console exporter의 실제 Span 출력과 단계별 시간을 확인하려면 API Pod stdout 로그에서 동일 Trace ID를 검색해야 한다.

이번 요청의 모델 호출 지연시간 합계는 최적화 전 기준값으로 보존한다. 불필요한 모델 호출을 줄이기 전에 각 Sol 호출의 목적을 식별하고, 보안·학습 범위·출력 검증을 유지하는 회귀 테스트를 수행한다.
