# AWS AI Tutor

**AWS 자격증 학습을 위한 RAG 기반 AI 학습 플랫폼**

IT 입문자를 대상으로 AWS 학습 콘텐츠, AI 튜터, 객관식·서술형 평가, 모의시험, 취약 단원 분석 및 시험 관제 기능을 제공하는 학습 관리 시스템(LMS).

## 1. Project Overview

| 항목 | 내용 |
|---|---|
| 프로젝트 기간 | 2026.12.18 ~ 2026.12.24 |
| 프로젝트 유형 | 부트캠프 2차 세미 프로젝트 |
| 개발 인원 | 3명 |
| 담당자 | 박혜윤 |
| 담당 영역 | AI 백엔드, 데이터베이스, 학습 콘텐츠, LLMOps, 컴퓨터 비전 |

본 저장소는 3인 팀 프로젝트에서 박혜윤이 작성한 소스·실험·학습 자료를 선별한 **개인 공개 포트폴리오**이다. 단독 변경 파일은 검토한 버전을 유지하고, 후속 팀원 변경이 있는 개인 제작 파일은 개인 마지막 버전을 보존했다. 공동 파일은 개인 변경 부분만 별도 기록했다. 전체 팀 프로젝트는 비공개로 보존하며, 이 저장소만으로 모든 기능을 실행할 수 있는 것은 아니다. [기여 이력](docs/contribution_history.md) · [공동 파일 기여](docs/personal_integration_changes.md) · [라이선스·공개 범위](THIRD_PARTY_NOTICES.md).

## 2. Key Achievements

| 성과 | 결과 | 실험 조건 |
|---|---|---|
| RAG 검색 성능 Hit@1 | 73.33% → 83.33% | 임베딩 모델 및 Parent-Child 청킹 비교 |
| LLM 비교 평가 | 8종 · 480건 | 실모델 응답 479건, 실패 1건 |
| 혼합 모델 라우팅 | 예상 생성 비용 73.1% 절감 | Sol 단독 대비 29문항 시뮬레이션 |
| AI 하네스 판정 | 95% → 100% | 고정 경계 사례 60건 수정 후 재평가 |
| AI 백엔드 통합 회귀 | 213/213 통과 | 9개 그룹, 로컬 통합 환경 |
| YOLO 브라우저 시험 관제 | 4.94 FPS | 목표 5 FPS, 서버 영상 추론 없음 |
| 학습 콘텐츠 및 문제은행 | 콘텐츠 50개, 문제 90문항 | 객관식 50 · 서술형 10 · 모의시험 30 |
| 공통 DB 설계 | 초기 업무 테이블 37개 | 기존 인증 및 이후 마이그레이션 구조 별도 |
| 운영 RAG 데이터 | 임베딩 635개 | 자체 132 · 공식 문서 503 |
| AWS 공식 문서 추가 | 검색 근거 확보율 80% → 97.5% | 로컬 통제 실험, 핵심 사실 40개 |
| HITL AI 판정 | 30/30 | 판정 사례 평가, 실제 강사 승인 성공률 아님 |
| 페르소나 실모델 테스트 | 5종, 튜터 요청 86건 | 로컬, 정상 요청 78건 중 근거 부족 8건 |
| Lambda 자동 임베딩 | 오프라인 23/23, 실제 DB 8/8 | 로컬 검증, 운영 Lambda 실행 확인 |

평가 수치는 개별 실험 조건에 한정된다. 비용 절감은 시뮬레이션 결과로 실제 운영 전체 비용 절감률이 아니다.

## 3. System Architecture

```mermaid
flowchart TD
    UI[React 학습 플랫폼 / 학습·AI 튜터·평가·YOLO 시험 관제] --> API[FastAPI · LangGraph / 입력·출력 하네스와 요청 분류]
    API --> RAG[RAG 검색 / Bedrock · pgvector]
    API --> LLM[LLM 라우팅 / LiteLLM · Luna · Sol]
    API --> MCP[MCP 학습 정보 및 도구 조회]
    API --> HITL[AI 채점 · HITL / 평가 검증 및 이의신청]
    API --> DB[PostgreSQL · Amazon RDS]
    RAG --> DB
    MCP --> DB
    HITL --> DB
    S3[Amazon S3] --> Lambda[AWS Lambda 자동 임베딩]
    Lambda --> RAG
    Lambda --> DB
    API --> Obs[OpenTelemetry · Prometheus · Grafana · CloudWatch]
```

## 4. Tech Stack

| 영역 | 사용 기술 |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy, Alembic |
| AI / Agent | LangGraph, LiteLLM, MCP, OpenAI API |
| RAG | Amazon Bedrock, Cohere Embed v4, Parent-Child Chunking |
| Database | PostgreSQL 16, pgvector, Amazon RDS |
| Computer Vision | YOLO26n, ONNX Runtime, ONNX Runtime Web, WASM |
| Frontend | React, Vite |
| Observability | OpenTelemetry, Prometheus, Grafana, CloudWatch |
| Infrastructure | AWS EKS, S3, Lambda, ECR, Terraform, Helm, Argo CD |
| Development | Docker, GitHub Actions |

## 5. Technical Documentation

각 문서에는 설계 배경, 구현 내용, 실험 결과, 검증 코드, 개선 과정 및 기술적 한계를 기록하였다.

| No. | 기술 문서 | 주요 내용 |
|---|---|---|
| 01 | [학습 콘텐츠 및 평가 데이터 설계](docs/data/learning_content_design.md) | 콘텐츠 50개, 문제은행 90문항, 데이터 검증 |
| 02 | [공통 DB 설계·구축 및 검증](docs/database/db_setup_and_validation.md) | 스키마, ORM, 마이그레이션, 무결성 |
| 03 | [RAG 설계 및 검색 성능 평가](docs/ai/rag_retrieval_design.md) | 임베딩, 청킹, 공식 문서 비교 |
| 04 | [LLM 비교 평가 및 모델 라우팅](docs/ai/llm_evaluation_and_routing.md) | 8종 비교, 비용·성능 최적화 |
| 05 | [AI 하네스 및 HITL 설계](docs/ai/harness_hitl_design.md) | 가드레일, 오탐 개선, AI 채점·이의신청 |
| 06 | [LangGraph 및 MCP 통합 설계](docs/ai/tutor_workflow_design.md) | 실행 경로, 도구, 상태 관리 |
| 07 | [Lambda 자동 임베딩 파이프라인](docs/ai/automatic_embedding_pipeline.md) | 이벤트 기반 처리, 중복 방지 |
| 08 | [OpenTelemetry 관측성 설계](docs/ai/observability_design.md) | Trace, Span, SDK 검증 및 지연 분석 |
| 09 | [페르소나 기반 AI 튜터 검증](docs/ai/persona_evaluation.md) | 가상 학습자 5종, 실모델 실패 분석 |
| 10 | [YOLO 기반 브라우저 시험 관제](docs/vision_monitoring_design.md) | 모델 비교, INT8 양자화, FP32 선정 |
| 11 | [AI 문제 생성 및 의도 기반 라우팅](docs/ai/topic_quiz_routing.md) | 문제은행·신규 생성 분리, 운영 장애 수정 |
| 12 | [운영 통합 검증 및 트러블슈팅](docs/ai/operational_validation.md) | 데이터 이관, HTTP 500 해결, 배포 후 검증 |
| 13 | [개인 기여 범위·주요 성과 및 프로젝트 회고](docs/project_contributions_and_retrospective.md) | 주요 PR, 기술적 의사결정, 협업, 회고 및 개선 계획 |

### Experimental Evidence

- [RAG 검색 성능 실험·공식 문서 비교 20문항 상세 결과](docs/ai/evidence/rag/)
- [LLM 모델 비교 실험·487회 호출·480개 평가 및 58개 후속 응답](docs/ai/evidence/llm/)
- [하네스 및 HITL 평가·경계 60건 및 서술형 채점 40건](docs/ai/evidence/harness/)
- [Lambda 구현 검증](docs/ai/evidence/lambda/)
- [OpenTelemetry 검증](docs/ai/evidence/otel/)
- [자체 제작 문제은행 90문항 및 학습 콘텐츠 50개 (SQL)](backend/app/database/seeds/02_seed_v9.4.sql)
- [페르소나 실행 결과 6개 및 분석 코드](docs/ai/evidence/persona/)
- [YOLO 모델 성능 비교](vision/results/)

## 6. Repository Structure

| 경로 | 내용 |
|---|---|
| [docs/](docs/) | 기술 설계·검증 문서, 개인 기여 이력 및 공개 기준 |
| [backend/](backend/) | AI 튜터·하네스·LangGraph·MCP·DB·Vision 소스와 검증 발췌 |
| [frontend/src/learner/vision/](frontend/src/learner/vision/) | 브라우저 시험 관제 구현 |
| [frontend/public/images/learning/](frontend/public/images/learning/) | 자체 제작 AWS 학습 다이어그램 50장 |
| [lambda/content_processor/](lambda/content_processor/) | Lambda 자동 임베딩 구현 및 테스트 |
| [vision/](vision/) | 모델 비교 실험 코드와 측정값 (가중치 제외) |

독립 실행 가능한 완성형 서비스가 아닌 개인 기여 발췌이다. 공유 설정, 운영 자격증명, 재배포 제한 외부 원문, 모델 가중치와 배포 패키지는 제외했다. 자체 제작 문제은행 90문항과 가명 처리한 합성 학습자 실험 결과는 포함한다. 로컬 테스트에 필요한 DB·모델·환경변수는 별도로 준비해야 하며 운영 환경에는 실행하지 않는다.

## 7. My Contributions

| 영역 | 개인 기여 범위 |
|---|---|
| 학습 데이터 | 학습 콘텐츠, 문제은행, 채점 기준 제작 |
| Database | 공통 스키마, ORM, 마이그레이션, 무결성 검증 |
| AI Backend | RAG, LangGraph, MCP 도구, AI 튜터 |
| LLMOps | 모델 비교, 라우팅 정책, 비용 분석 |
| AI Safety | 입력·출력 하네스, AI 채점 및 HITL |
| Automation | Lambda 자동 임베딩, OpenTelemetry 계측 |
| Computer Vision | YOLO 모델 실험, 브라우저 추론, 시험 관제 API |
| Evaluation | 회귀 테스트, 페르소나 테스트, 운영 장애 분석 |

프론트엔드 전체 구성 및 AWS 인프라 구축·배포는 팀원 담당 영역이며, 본인이 수행한 브라우저 시험 관제 등 일부 프론트엔드 기능과 공동 운영 검증은 해당 기술 문서에서 구분하였다.
