# AWS Lambda 기반 RAG 콘텐츠 자동 임베딩 파이프라인

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.

- 프로젝트: AWS AI Tutor
- 담당: 박혜윤
- 개발일: 2026-12-23
- 주요 기술: AWS Lambda, S3, Amazon Bedrock, Amazon RDS, PostgreSQL, pgvector
- 팀 PR: #79
- 운영 인프라 배포: 인프라 담당자

## 1. 구현 배경 및 목적

초기 RAG 시스템에서는 학습 콘텐츠 제작 후 별도로 청킹, 임베딩 생성, DB 적재를 실행하였다. 운영 중 콘텐츠 수정 때마다 전체 임베딩을 다시 생성하면 불필요한 API 비용과 관리 부담이 발생한다. 이를 개선하기 위해 S3 이벤트 기반 서버리스 임베딩 처리기를 구현하였다.

| 기존 방식 | 개선 방식 |
|---|---|
| 수동 임베딩 실행 | S3 이벤트 기반 Lambda 실행 |
| 전체 콘텐츠 재처리 | 변경 청크만 임베딩 |
| 중복 임베딩 호출 가능 | 기존 유효 벡터 재사용 |
| 수동 데이터 정합성 확인 | 원본·벡터 검증 |
| 별도 실행 환경 | 서버리스 실행 |

## 2. 자동 임베딩 아키텍처

```mermaid
flowchart TD
 A[PostgreSQL 등록 단원·섹션] --> B[S3 raw/ JSON 스냅샷]
 B -->|ObjectCreated 이벤트| C[Lambda 원본 검증·청킹·변경분 감지]
 C -->|동일 청크| D[기존 벡터 재사용]
 C -->|신규 또는 변경| E[Bedrock Cohere Embed v4]
 D --> F[RDS pgvector 원자적 갱신]
 E --> F
 F --> G[S3 processed/ 상태 기록]
 C -->|유효하지 않은 원본| G
```

관리자 콘텐츠 수정 API에서 S3 스냅샷을 자동 업로드하는 연결은 후속 작업이다. 현재 처리기는 확정된 스냅샷의 S3 업로드부터 실행한다.

## 3. 기존 RAG 시스템과 호환성

| 항목 | 설정 |
|---|---|
| 임베딩 모델 | Cohere Embed v4 |
| 모델 ID | global.cohere.embed-v4:0 |
| 리전 | ap-northeast-2 |
| 차원 | 1,024 |
| 문서 입력 유형 | search_document |
| 질의 입력 유형 | search_query |
| 정규화 | L2 Normalization |
| 검색 유사도 | Cosine Similarity |
| 청킹 | 소제목 기반 Parent-Child, 120자 미만 블록 병합 |

임베딩·청킹 비교 실험에서 선택한 기존 RAG 구조와 모델을 유지하였다.

| 기존 운영 RDS 초기 이관 데이터 | 청크 수 |
|---|---:|
| 자체 학습 콘텐츠 | 132 |
| AWS 공식 문서 | 503 |
| 합계 | 635 |

635개는 기존 임베딩 초기 이관 결과이며 Lambda 자동 처리 실적이 아니다. Lambda는 이후 자체 학습 콘텐츠 신규 등록·변경에 대응하며 공식 문서 수집·갱신은 범위에서 제외하였다.

## 4. 원본 데이터 검증

허용된 S3 버킷의 raw/ 경로, SHA-256 및 객체 키, JSON 구조와 스키마 버전, 단원 UUID, 등록된 섹션 코드·제목·본문·순서, 중복 섹션, 임베딩 모델 등록 상태 등을 검증한다.

객체 키: `raw/<unit_uuid>/<sha256_of_exact_utf8_json>.json`  
결과 키: `processed/<unit_uuid>/<sha256>.json`

| 제한 항목 | 값 |
|---|---:|
| 원본 최대 크기 | 2,000,000 bytes |
| 섹션 수 | 최대 100 |
| 청크 수 | 최대 512 |
| 청크 길이 | 최대 24,000자 |
| 임베딩 차원 | 1,024 |

입력을 임의로 잘라 처리하지 않고 제한 초과·원본 불일치 시 거부한다.

## 5. 변경분 감지 및 임베딩 비용 최적화

| 기존 청크 | 수정된 청크 | 처리 |
|---|---|---|
| A | A | 재사용 |
| B | B | 재사용 |
| C | C' | 신규 임베딩 |
| D | D | 재사용 |
| E | E | 재사용 |

가상 동작 예시: 전체 5회 호출 대신 변경 청크 1회만 호출한다. 실제 운영 비용 감소율을 측정한 결과는 아니다.

재사용 조건은 동일 섹션 코드·본문·임베딩 모델·유효 차원 및 유한하고 크기가 0이 아닌 벡터이다. 동일 콘텐츠 재처리 시 Bedrock 0회, 기존 청크 ID 및 문서 버전 유지가 로컬 테스트에서 검증되었다. 변경 청크만 신규 호출한다.

이것은 임베딩 결과 재사용이며 튜터 답변 캐싱이나 LLM 프롬프트 캐싱과 별개다.

## 6. 데이터 정합성 및 장애 대응

| 문제 | 대응 |
|---|---|
| 동일 S3 이벤트 반복 | 기존 벡터 재사용 |
| 동일 단원 동시 처리 | PostgreSQL Advisory Lock |
| 이전 콘텐츠 이벤트 | DB 원본 대조 후 거부 |
| 생성 도중 원본 변경 | 최종 저장 직전 원본 재검증 |
| Bedrock 실패 | 기존 벡터 보존 및 검색 제외 |
| 저장 도중 실패 | 트랜잭션 롤백 |
| S3 결과 기록 실패 | 재처리 시 기존 벡터 재사용 |
| 잘못된 벡터 | 유효성 검사 후 실패 |
| Lambda 남은 시간 부족 | 사전 검사 및 재시도 가능 오류 |

문서 상태 processing은 검색 제외, ready는 검색 허용, failed는 기존 벡터를 물리적으로 유지하되 검색 제외한다. 신규 벡터 저장과 문서 버전 갱신을 한 트랜잭션으로 처리한다. 기존 검색 이력 및 source_snapshot은 유지되나 전체 과거 벡터 버전을 영구 보관하지 않는다. 실행이 강제 종료되어 processing으로 남는 경우 재처리·DLQ 운영 검증이 필요하다.

## 7. 보안 및 AWS 운영 환경

| 항목 | 설정 |
|---|---|
| DB 접속정보 | AWS Secrets Manager |
| RDS 연결 | TLS verify-full |
| 인증서 | RDS CA 번들 |
| 콘텐츠 S3 읽기 | raw/ |
| 콘텐츠 S3 쓰기 | processed/ |
| Bedrock 호출 | 지정 모델 |
| 실행환경 | Python 3.12, Linux x86_64 |
| 메모리 | 512MB |
| 현재 Terraform Timeout | 300초 |
| 로그 | CloudWatch |

처리 로그에 원본 본문, 인증정보 및 외부 API 예외 전문을 기록하지 않는다. raw/만 실행 트리거로 설정하여 processed/ 결과 파일 생성에 따른 재귀 실행을 방지한다. AWS 인프라 설정과 배포는 인프라 담당자가 수행하였다.

## 8. 오프라인 기능 검증

2026-12-23 최초 검증 및 2026-12-28 GitHub 소스 재검증: **23/23 통과**.

| 검증 영역 | 주요 검사 |
|---|---|
| 원본 검증 | JSON 구조·해시·경로·중복 섹션 |
| 청킹 | 제목 유지·소제목 분리 |
| 벡터 | 정규화·오류 벡터 거부 |
| 임베딩 처리 | 최초 생성·중복 호출 방지·부분 재사용 |
| 데이터 안전성 | 오래된 원본 거부·기존 데이터 보존 |
| 동시 실행 | 단원별 잠금 |
| S3 이벤트 | 정상·잘못된 버킷·변조된 파일 |
| 예외 | 로그 민감정보 제거·실행시간 검사 |

외부 AWS 서비스 호출 없이 독립적으로 검사하였다.

## 9. 실제 PostgreSQL·pgvector 통합 검증

2026-12-23 실제 로컬 PostgreSQL 16 및 pgvector: **8/8 통과**. Bedrock은 모의 호출하였다.

| 검증 항목 | 결과 |
|---|---|
| 신규 콘텐츠 및 벡터 최초 적재 | PASS |
| 1,024차원 벡터·코사인 검색 | PASS |
| 동일 콘텐츠 재처리·추가 호출 0회 | PASS |
| 실패 시 기존 벡터 보존·검색 제외 | PASS |
| 변경 청크만 임베딩·원자적 버전 교체 | PASS |
| 오래된 이벤트의 Bedrock 호출 방지 | PASS |
| 동시 처리 잠금 | PASS |
| 저장 중 실패 시 전체 롤백 | PASS |

문서 갱신 후 기존 검색 이력의 source_snapshot 보존도 확인하였다.

## 10. Lambda 배포 패키지 및 런타임 검증

build.py로 Linux x86_64 Python 3.12용 ZIP을 생성하였다. Windows 개발 폴더 전체를 압축한 것이 아니라 실행 코드 3개, Linux psycopg 바이너리와 의존 패키지, RDS CA만 패키징한다.

| 항목 | 결과 |
|---|---|
| ZIP 생성 | PASS |
| Python 3.12 런타임 | PASS |
| psycopg 3.3.10 바이너리 | PASS |
| boto3 로딩 | PASS |
| RDS CA 로딩 | PASS |
| S3 TestEvent | PASS |

실행 로그: `PASS: Lambda runtime, psycopg binary, RDS TLS CA, S3 test event`

### 배포 산출물 재확인 (2026-12-28)

| 항목 | 값 |
|---|---|
| 파일명 | content_processor.zip |
| 파일 크기 | 4,552,051 bytes |
| ZIP 내부 파일 | 763개 |
| ZIP 무결성 | 정상 |
| handler.py, processor.py, repository.py | GitHub 소스와 바이트 단위 일치 |
| SHA-256 | b0e842bec6a6563ff1236d8df318504db65e0c575b8eb09d386e3a75733060ac |

사용자가 보관했던 배포용 ZIP 원본이며 운영 함수 CodeSha256과 직접 대조한 것은 아니다. 비밀값 패턴, 개인키·인증 파일 검사에서 실제 인증정보를 발견하지 않았다. 포함된 rds-ca.pem은 공개 CA 인증서 3개를 포함하며 개인키가 아니다.

## 11. 운영 배포 및 실행 확인

2026-12-23 인프라 담당자의 보고로 S3 트리거를 통한 Lambda 실행과 RDS 연결·조회·처리 결과 저장을 확인하였다. 이후 CloudWatch에서 확인한 실행 기록은 다음과 같다.

| 지표 | 값 |
|---|---:|
| Duration | 3,005.52ms |
| Billed Duration | 3,121ms |
| Init Duration | 114.58ms |
| Memory Size | 512MB |
| Max Memory Used | 116MB (약 22.7%) |
| 처리 상태 | rejected |

실제 AWS Lambda 실행 및 로그 기록은 확인되었다. 다만 해당 실행은 rejected이므로 실제 신규 콘텐츠 Bedrock 임베딩 성공·운영 RDS 신규 벡터 저장·운영 멱등성·정상 평균 지연시간 및 부하 성능을 검증 완료로 판단하지 않는다. 거부 원인은 processed 결과 JSON 미확보로 확정하지 않았다. 3,005.52ms는 거부 처리 사례의 실행시간이지 정상 임베딩 전체 성능이 아니다.

## 12. 최종 검증 현황

| 항목 | 상태 |
|---|---|
| Lambda 처리 기능 | 구현 완료 |
| 오프라인 테스트 | 23/23 |
| 실제 PostgreSQL·pgvector | 8/8 |
| 배포 ZIP 및 공식 런타임 | 확인 완료 |
| PR #79 | 머지 완료 |
| 운영 배포 및 실행 로그 | 확인 완료 |
| 실제 운영 신규 벡터 적재 | 미확인 |
| 관리자 콘텐츠 API 자동 연동 | 미구현 |
| 운영 부하·비용 절감 측정 | 미실시 |

## 13. 구현 성과 및 개선 방향

- S3 이벤트 기반 서버리스 임베딩 처리기
- 기존 RAG와 임베딩 모델 호환성 유지
- 변경 청크 재사용, 멱등성·동시성 제어
- 트랜잭션 기반 버전 갱신 및 실패 시 기존 벡터 보존
- 오프라인 및 실제 DB 총 31개 검사 통과
- AWS Lambda 운영 배포 및 실행 확인

| 후속 개선 | 목적 |
|---|---|
| 관리자 API 및 S3 연결 | 수정부터 임베딩까지 완전 자동화 |
| 실패 재처리·DLQ 검증 | 비동기 처리 안정성 |
| Bedrock 배치 임베딩 검토 | API 호출 및 실행시간 감소 |
| 정상 처리 성능 측정 | 처리량·지연·비용 기준 |
| 공식 문서 자동 갱신 | 외부 지식 최신성 |

## 14. 구현 및 검증 자료

| 파일 | 역할 |
|---|---|
| [handler.py](../../lambda/content_processor/handler.py) | S3 이벤트 및 AWS 서비스 연결 |
| [processor.py](../../lambda/content_processor/processor.py) | 원본 검증·청킹·벡터 검증 |
| [repository.py](../../lambda/content_processor/repository.py) | DB 잠금·벡터·트랜잭션 |
| [export_manifest.py](../../lambda/content_processor/export_manifest.py) | 등록 콘텐츠 스냅샷 |
| [build.py](../../lambda/content_processor/build.py) | 배포 ZIP 생성 |
| [test_processor.py](../../lambda/content_processor/test_processor.py) | 오프라인 테스트 23건 |
| [verify_db.py](../../lambda/content_processor/verify_db.py) | 실제 DB 테스트 8건 |

[기존 기술 문서](content_ingestion_lambda.md) · [배포 산출물 및 검증 기록](evidence/lambda/README.md)
