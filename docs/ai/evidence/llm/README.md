# LLM 비교 평가 근거 자료

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.

실험일 2026-12-20, DB 이관 2026-12-23, 보존 2026-12-28. 상위 문서: [LLM 모델 비교 평가 및 비용 최적화](../../llm_evaluation_and_routing.md).

| 자료 | 내용 |
|---|---|
| generation_benchmark_v2.zip | 최초 5종 모델 비교 benchmark.py, 실행 스크립트, 설정, 평가 질문 |
| generation_benchmark_gpt6.zip | GPT-6 계열 3종 실험 코드 및 데이터 |
| generation_results_v2.zip | results(2).jsonl (307회 호출), contexts.json |
| generation_results_gpt6.zip | results(1).jsonl (180회 호출) |
| aws_tutor_model_evaluation_rows.csv | 문항별 평가 결과 480건 |
| model_summary.json | 이관 데이터에 보존된 모델별 집계 |
| luna_followup.zip | 29개 후속 질의 실험 코드와 사례 |
| followup_results.zip | 실제 응답 58건 및 사례·요약 |
| aws_tutor_model_eval_db_import.zip | 실제 평가 데이터 이관 payload, SQL, 검증 스크립트 |

원본 응답, 평가 CSV, 검색 문맥, 후속 질문 응답, 이관 payload는 수정하지 않았다. 원본 6개 소스의 SHA-256과 당시 이관 패키지의 기록이 일치함을 확인했다. 단, 최초 5종 실험 benchmark.py의 로컬 평문 DB 접속 문자열을 BENCHMARK_DATABASE_URL 환경변수로 교체했고, 이관 README의 임시 테스트 DB 비밀번호는 실행 시 생성하도록 변경했다. 따라서 두 보존 ZIP의 파일 해시는 과거 원본 ZIP 해시와 다르다. 기존 payload의 해시는 그대로이다. LiteLLM 설정은 환경변수를 참조하고, 실험 게이트웨이 키는 실행 시 동적으로 생성한다.

압축 파일에는 본 프로젝트의 내부 질문·문맥과 AWS 공개 예제의 원문·평가 기준이 포함되어 있다. 현재 개인 비공개 저장소에서 증거 보존용으로만 관리한다. 추후 공개 포트폴리오에는 외부 문제·문서 원문 및 내부 식별자 등 재배포 가능 여부를 별도로 검사한 요약/익명화 자료만 옮긴다.

실행 전 로컬 전용 DB 및 AWS/OpenAI 인증, LiteLLM 환경이 필요하다. 모델 호출은 비용을 발생시킨다. 기존 결과의 보존을 위해 재실행은 별도 사본에서 수행한다. 이관 패키지 테스트는 독립 테스트 DB에서만 실행하며 운영 이관은 별도 승인·권한이 필요하다. 이번 문서화에서 실제 모델/API/DB를 재실행하지 않았다.

## 공개 저장소에 반영한 자료

- [model_summary.json](model_summary.json)
- [aws_tutor_model_evaluation_rows.csv](aws_tutor_model_evaluation_rows.csv)
- [code/aws_tutor_model_eval_db_import/prepare_payload.py](code/aws_tutor_model_eval_db_import/prepare_payload.py)
- [code/aws_tutor_model_eval_db_import/import.sql](code/aws_tutor_model_eval_db_import/import.sql)
- [code/aws_tutor_model_eval_db_import/verify.sql](code/aws_tutor_model_eval_db_import/verify.sql)
- [code/aws_tutor_model_eval_db_import/test_assert.sql](code/aws_tutor_model_eval_db_import/test_assert.sql)
- [code/aws_tutor_model_eval_db_import/test_run.sh](code/aws_tutor_model_eval_db_import/test_run.sh)
- [code/aws_tutor_model_eval_db_import/test_schema.sql](code/aws_tutor_model_eval_db_import/test_schema.sql)
- [code/generation_benchmark_v2/benchmark.py](code/generation_benchmark_v2/benchmark.py)
- [code/generation_benchmark_v2/run.ps1](code/generation_benchmark_v2/run.ps1)
- [code/generation_benchmark_v2/config.yaml](code/generation_benchmark_v2/config.yaml)
- [code/generation_benchmark_gpt6/benchmark.py](code/generation_benchmark_gpt6/benchmark.py)
- [code/generation_benchmark_gpt6/run.ps1](code/generation_benchmark_gpt6/run.ps1)
- [code/generation_benchmark_gpt6/config.yaml](code/generation_benchmark_gpt6/config.yaml)
- [code/luna_followup/followup.py](code/luna_followup/followup.py)
- [code/luna_followup/run.ps1](code/luna_followup/run.ps1)
- [code/luna_followup/config.yaml](code/luna_followup/config.yaml)

목록에 없는 원본은 비공개 보존 자료이다. 실행 코드 발췌에는 원본 질문 데이터나 의존성 일부가 빠져 있을 수 있다.
