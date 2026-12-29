# Lambda 배포 산출물 및 검증 기록

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.

- content_processor.zip: 2026-12-23 제작된 사용자 보관 원본, 4,552,051 bytes, SHA-256 `b0e842bec6a6563ff1236d8df318504db65e0c575b8eb09d386e3a75733060ac`.
- 763개 내부 파일의 ZIP 무결성 확인. 핵심 소스 3개 GitHub와 일치. Linux x86_64 psycopg 3.3.10 및 CA 번들 포함. 비밀값·개인키 패턴 검사 결과 실제 인증정보 발견되지 않음.
- 운영 배포 코드와 직접 hash 대조하지 않았음. 원본 배포 패키지는 실행 파일 및 제3자 의존 라이브러리를 포함하므로 재사용 전 라이선스와 실행환경 검토.

## 2026-12-23 실제 로컬 DB 터미널 출력 (경로·접속 정보 제외)

```text
PASS actual pgvector initial insert
PASS real pgvector cosine search and 1024 dimensions
PASS duplicate preserves chunk IDs, zero extra calls
PASS failure retains old rows, blocks stale search
PASS changed child only; atomic version replace and history snapshot preserved
PASS stale event does not call Bedrock
PASS competing worker cannot acquire unit lock
PASS mid-commit failure rolls back document version and all chunks
REAL PGVECTOR: 8/8 PASS; Bedrock calls simulated, no external charges
```

## 공식 Lambda 컨테이너 출력

```text
PASS: Lambda runtime, psycopg binary, RDS TLS CA, S3 test event
```

## 2026-12-28 GitHub 소스 재검증

`python -m unittest -v test_processor`: Ran 23 tests; OK (23/23). 외부 AWS 호출 없음.

## 2026-12-23 CloudWatch 실행 로그 관측 (식별자 생략)

- 처리 상태: rejected
- Duration 3005.52ms; Billed Duration 3121ms
- Memory Size 512MB; Max Memory Used 116MB; Init Duration 114.58ms

운영 로그는 거부 처리이며 신규 임베딩 성공 증거가 아니다. processed/ ready 결과 원본 미확보. 로컬 DB/런타임 출력 및 CloudWatch 지표는 당시 사용자가 공유한 실행 기록의 발췌이다.

[설계 및 검증 문서](../../automatic_embedding_pipeline.md)

## 공개 저장소에 반영한 자료

- [Lambda 콘텐츠 처리 전체 소스·검증 코드](../../../../lambda/content_processor/)

목록에 없는 원본은 비공개 보존 자료이다. 실행 코드 발췌에는 원본 질문 데이터나 의존성 일부가 빠져 있을 수 있다.
