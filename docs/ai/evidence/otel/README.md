# OpenTelemetry 검증 기록

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.

기존 소스 및 테스트: backend/app/ai/engine/trace_hooks.py, backend/tests/ai/verify_otel.py.

## 2026-12-23 사용자 실행 결과 (로컬 경로 제외)

```text
test_console (__main__.TestTracing.test_console) ... ok
test_disabled (__main__.TestTracing.test_disabled) ... ok
test_invalid_config (__main__.TestTracing.test_invalid_config) ... Unsupported AI trace exporter; traces disabled
ok
test_otlp (__main__.TestTracing.test_otlp) ... ok

----------------------------------------------------------------------
Ran 4 tests in 0.799s

OK
```

## 운영 관리자 DB Trace 기록

SQL 주제 지정 연습문제 정상 생성. Sol 1976, 3863, 1603ms; Luna 3130ms; 모델 호출 합계 10572ms. 입력 및 출력 허용 각각 4건. 애플리케이션 DB 기록이며 OTel Span 수집 결과가 아니다. 12월 24일 Pod 로그의 healthz/readyz/metrics 응답 외 AI Span은 미확보.

근거는 당시 공유된 터미널 출력, 기존 기술 문서 및 운영 확인 기록의 발췌이다. 운영 Collector, 중앙 추적 저장소, 병목 단계별 시간은 미검증. [설계 문서](../../observability_design.md).

## 공개 저장소에 반영한 자료



목록에 없는 원본은 비공개 보존 자료이다. 실행 코드 발췌에는 원본 질문 데이터나 의존성 일부가 빠져 있을 수 있다.
