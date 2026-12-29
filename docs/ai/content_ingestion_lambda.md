# S3 → Lambda → Bedrock → pgvector 콘텐츠 자동 임베딩

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.

- 작성일: 2026-12-23
- 담당: AI 백엔드
- 상태: 구현·로컬 DB·배포 패키지 검증 및 AWS Lambda 운영 배포 완료; 실제 이벤트 기반 자동 처리 검증 대기

## 1. 구현 목적

학습 콘텐츠 신규 등록 및 수정 시 수동 임베딩 생성·DB 적재를 자동화한다. 기존 RAG 검색 구조와 임베딩 모델 및 DB 스키마를 유지하며 S3 이벤트 기반 처리 파이프라인을 구현한다.

## 2. 처리 아키텍처 및 설계

```mermaid
flowchart TD
    A[관리자 콘텐츠 등록·수정 / PostgreSQL] --> B[S3 raw 스냅샷 업로드]
    B --> C[Lambda 원본 검증 · 청킹 · 변경 감지]
    C --> D[Bedrock Cohere Embed v4]
    D --> E[RDS pgvector 원자적 갱신]
    C -->|기존 벡터 재사용| E
    E --> F[S3 processed 상태 기록]
```

관리자 콘텐츠 등록 API 연동 및 AWS 운영 배포는 별도 적용 대상이다.

기존 RAG 검색, 모델, DB 스키마를 유지한다. 기존 자체 학습 자료는 단원 5개,
부모 섹션 50개, 로컬 측정 자식 청크 132개였다. 공식 문서 캐시는 별도의
tutor_aws.pages/chunks에 51/503건을 로컬 적재했던 기존 작업이며 이 Lambda로
공식 문서 수집/초기 이관을 다시 수행하지 않는다. 운영 RDS 초기 이관 및 635개 벡터 무결성 확인을 완료했다.

신규·수정 LMS 콘텐츠는 권한 있는 관리자 서버가 기존 units/sections를 등록·수정한 뒤,
해당 단원 전체의 확정된 Markdown 스냅샷을 S3 raw/에 JSON으로 업로드한다.
Lambda는 원본이 등록된 단원 및 모든 섹션의 순서·코드·제목·본문과 일치할 때만
처리한다. 임의 PDF, 외부 URL, 시험 문제, 사용자 자료 등은 이 버전의 입력 대상이 아니다.

1. S3 ObjectCreated 이벤트에서 승인된 버킷과 raw/ 경로 확인.
2. JSON 본문 SHA-256과 객체 키 일치, 크기, 단원 UUID 및 섹션 구조 검증.
3. 단원별 PostgreSQL advisory lock 확보 및 DB 원본 대조.
4. 기존 제목/소제목 기준 청킹, 120자 미만 블록 병합, 제목을 자식 본문 앞에 추가.
5. 동일 모델·동일 자식 본문의 유효한 벡터 재사용. 미존재/변경분만 Bedrock 호출.
6. 최종 트랜잭션에서 원본과 모델을 재검증하고 버전·청크·처리 상태 원자적 반영.
7. processed/에 상태 JSON(ready/rejected/failed) 기록. raw만 트리거하여 재귀 방지.

기존 query는 search_query, 문서는 search_document, Cohere Embed v4
(global.cohere.embed-v4:0), 서울 ap-northeast-2, 1024차원, truncate=NONE.
벡터 길이·유한성·0 벡터를 검증하고 L2 정규화한다. 이전 벤치마크와 동일한 검색 모델이다.

## 3. 데이터 안전성 및 재처리

- 동일 입력(내용·모델·유효 벡터 일치) 재실행 시 Bedrock 0회, 청크 ID와 버전 유지.
- 변경된 청크만 신규 호출. 기존 청크는 저장 성공 전까지 삭제하지 않는다.
- 원본이 변경됐으면 기존 documents.status를 processing으로 변경한다. 검색은 이미
  ready만 읽으므로 새 원본과 이전 벡터가 혼합되어 조회되는 것을 피한다.
- 실패하면 failed로 바꾸고 과거 벡터는 물리적으로 유지한다. 처리된 단원의 검색은
  성공할 때까지 제외된다. 강제 종료 시 processing으로 남을 수 있으므로 재처리/DLQ가 필요하다.
- 한 단원 한 문서, 현재 버전만 보관하는 기존 제약을 사용한다. 성공한 교체에서 이전
  document_chunks가 삭제되면서 retrieval_logs.chunk_id는 ON DELETE SET NULL로 바뀌지만
  retrieval_logs와 source_snapshot은 남는다. 이전 전체 벡터 및 본문 영구 보관을 제공하지 않는다.
- 동시 실행 방지 및 최종 원본 재검증, 오래된 S3 이벤트 거부. DB 반영 후 상태 파일
  저장이 실패하여 재시도해도 같은 콘텐츠의 임베딩을 다시 호출하지 않는다.
- 관리자 DB 수정과 S3 전송 사이에 오래된 벡터가 사용되지 않도록 관리자 API가 콘텐츠
  변경 트랜잭션 내 documents.status=pending을 함께 저장하고 커밋 후 스냅샷 업로드해야 한다.
  이 관리자 API 수정은 이번 AI 코드에 포함하지 않으며 팀원과 연동한다.
- 처리 로그에 원본 본문, 비밀값, 외부 API 오류 전문을 기록하지 않는다.

## 4. S3 계약

키: raw/<unit_uuid>/<sha256_of_exact_utf8_json>.json

입력 예시 (이미 DB 등록된 모든 섹션을 정렬 순서대로 포함):

```json
{"schema_version":1,"unit_id":"11223344-5566-7788-99aa-bbccddeeff00","sections":[{"code":"U01-S01","title":"객체 스토리지","body_markdown":"## 개념\n예시 학습 본문"}]}
```

export_manifest.py는 DB 읽기 전용으로 이 형식의 파일을 생성한다. 파일은 수정하지 않고
생성된 키 그대로 업로드해야 한다. 예시 UUID/본문을 운영 DB에 삽입하지 않는다.
최대 원본 2MB, 섹션 100개, 청크 512개, 단일 청크 24,000자. 초과 시 조용히 자르지 않고
거부한다. 대형 신규 자료의 분할이나 업로드 지원은 별도 검토한다.

상태 파일: processed/<unit_uuid>/<sha256>.json
- ready: version, chunks, reused
- rejected: reason (유효성 또는 오래된 원본)
- failed: reason (재시도 가능한 오류)

## 5. 인프라 담당 전달 사항

기존 Terraform의 Lambda/S3/IAM 골격 유지. 배포 전에 아래를 맞춘다.

| 항목 | 값 |
|---|---|
| handler | handler.lambda_handler |
| runtime / architecture | Python 3.12 / Linux x86_64 |
| model ID | global.cohere.embed-v4:0 |
| model region | ap-northeast-2 |
| trigger | content bucket raw/ ObjectCreated |
| result | 동일 버킷 processed/ |
| DB secret | username, password, (port), dbname 또는 DB_NAME |
| DB_SSLROOTCERT | /var/task/rds-ca.pem (승인된 RDS CA 번들) |
| DB 연결 | sslmode=verify-full, DB_HOST 실제 RDS DNS |
| DB 권한 | units/sections/models SELECT 및 잠금 권한, documents/document_chunks DML, 기존 FK 동작 |
| Lambda 권장 timeout | 300초부터 검증 후 조정 (현재 Terraform 60초) |
| 모니터링 | CloudWatch 오류·시간 초과, 비동기 실패 destination/DLQ 및 재처리 |

기존 AWS_TUTOR_REGION, S3_CONTENT_BUCKET, DB_HOST, DB_APP_SECRET_ARN,
EMBEDDING_MODEL_ID는 그대로 사용. DB_NAME(Secret에 dbname이 없는 경우)과
DB_SSLROOTCERT 설정을 추가로 합의한다. 자격증명은 코드/ZIP/Git에 넣지 않는다.
실제 Bedrock 모델 ARN/리전 정책, VPC 네트워크 및 운영 배포는 인프라 담당자의 역할이다. ZIP 빌드와 로컬 런타임 검증은 AI 담당자가 완료했다.
Lambda가 외부 서비스 호출에서 60초를 넘을 가능성이 있어 실측 전 300초를 권장한다.

## 6. 빌드 및 검증 방법

저장소 루트에서:
```bash
cd lambda/content_processor
python -m unittest -v test_processor
python build.py --rds-ca /path/to/verified-rds-ca.pem --out /path/to/content_processor.zip
```

build.py는 Python 3.12 Linux x86_64 바이너리 wheel을 설치하여
handler.py, processor.py, repository.py, CA 번들을 ZIP 루트에 패키징한다.
운영 AWS SDK(boto3)는 Lambda 런타임 제공 패키지를 사용한다.
ZIP을 Terraform lambda_artifact_path로 설정하기 전 실제 Linux 런타임 import를 확인한다.

실 DB 테스트는 폐기 가능한 로컬 PostgreSQL + pgvector DB(_test 이름)에 한한다.
TEST_DATABASE_URL을 비밀값 출력 없이 환경에 설정한 후:
```bash
python verify_db.py
```
실제 공통 DDL의 관련 테이블을 임시 스키마에 생성해 처음 적재, 재실행, 부분 수정,
실패, 검색 이력, 동시 잠금 및 stale 이벤트를 검증한다. 운영 DB에서 실행하지 않는다.

## 7. 검증 결과 및 미완료

- 오프라인 23건 및 Python 문법 검사 통과.
- 실제 로컬 PostgreSQL 16 + pgvector 검증 **8/8 통과**. Bedrock은 모의 호출이다.

| 검증 항목 | 결과 |
|---|---|
| 신규 콘텐츠 최초 적재 | 통과 |
| 1,024차원 벡터 및 코사인 검색 | 통과 |
| 동일 콘텐츠 재처리 및 임베딩 호출 방지 | 통과 |
| 처리 실패 시 기존 벡터 보존 및 검색 제외 | 통과 |
| 변경 청크만 임베딩 및 원자적 버전 교체 | 통과 |
| 오래된 이벤트 처리 방지 | 통과 |
| 동시 실행 잠금 | 통과 |
| 트랜잭션 중간 실패 시 롤백 | 통과 |

- 서울 리전 RDS CA 번들을 포함한 Python 3.12 Linux x86_64 ZIP 빌드 완료. 실제 Lambda Python 3.12 컨테이너에서 handler, psycopg, boto3 import, CA 및 S3 TestEvent 처리 확인.
- 운영 RDS 초기 635개 벡터 이관 완료. Lambda 자동 처리와는 별개다.
- AWS Lambda 운영 배포는 2026-12-23 체크리스트 및 담당자 진행 보고 기준 완료. 다만 실제 S3 ObjectCreated 이벤트부터 실 Bedrock 임베딩, 운영 RDS 자동 적재 및 재처리까지의 종단 간 운영 검증은 별도 확인이 필요하다.
- 프론트, 관리자 API, Terraform/Helm, DB 마이그레이션은 이번 코드 변경에 포함하지 않는다.

## 8. 기존 RAG 데이터와의 관계

| 데이터 | 청크 수 | 운영 적재 |
|---|---:|---|
| 자체 학습 콘텐츠 | 132 | 완료 |
| AWS 공식 문서 | 503 | 완료 |
| 합계 | 635 | 완료 |

기존 635개 벡터의 초기 운영 RDS 이관은 완료하였다. 이번 Lambda는 초기 이관을 반복하는 기능이 아니라 향후 자체 학습 콘텐츠 신규 등록·변경에 대응하는 자동화 기능이다. 공식 문서 자동 수집·갱신은 범위에서 제외한다.

## 9. 구현 범위 및 남은 검증

| 항목 | 상태 |
|---|---|
| Lambda 처리 로직 | 구현 완료 |
| 실 DB 검증 | 완료 |
| 배포 ZIP 제작 및 Linux 런타임 검증 | 완료 |
| 관리자 콘텐츠 등록 API 연동 | 대기 |
| AWS Lambda 운영 배포 | 완료 (2026-12-23 진행 보고) |
| 실제 S3 이벤트·Bedrock 호출·운영 RDS 자동 적재 및 검색 | 검증 대기 |


## 10. 2026-12-23 운영 배포 상태 갱신

- AWS Lambda 운영 배포는 완료로 보고되었다.
- 운영 RDS의 초기 635개 벡터 적재 완료와 Lambda 자동 처리 파이프라인의 실동작 검증은 서로 다른 항목이다.
- 실제 S3 업로드 이벤트, Lambda 실행 로그, Bedrock Cohere Embed v4 실호출, 운영 RDS 벡터 반영, 동일 이벤트 재처리 멱등성은 운영 통합 검증에서 확인해야 한다.
