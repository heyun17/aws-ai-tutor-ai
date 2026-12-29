# 페르소나 통합 검증 자료

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.

2026-12-23 로컬 실모델 실행 결과. 분석은 [persona_evaluation.md](../../persona_evaluation.md) 참고.

| 파일 | 내용 |
|---|---|
| aws_tutor_persona_tester_v2.zip | 당시 제작한 Python 테스터 원본(9개 파일, README와 모의 검증 포함) |
| P01_result.json ~ P05_result.json | 5개 합성 학생 실행 리포트 |
| tutor_evidence_anonymized.json | DB 추출: 하네스 439건, 메시지 170건, 검색 380건, 모델 호출 230건 |

원본 ZIP은 키 등 자격증명 패턴을 검사했다. 결과 JSON 6개는 UUID를 동일한 가명 UUID로 치환하고 테스트 계정 이메일을 P01~P05로 변경했다(메시지 email 필드는 persona로 변경). 합성 학생의 실제 질문, 응답, 채점 기준, 출처 제목·URL, 시간, 비용, 행 수 및 관계는 보존한다. 공개 재검토에서 외부 AWS 문서 발췌문 18개 필드(리포트 9개, DB 추출 9개)만 `[외부 문서 발췌 생략]`으로 대체했다. 재식별 매핑과 원본 계정 이메일은 포함하지 않는다. 85개 Trace ID와 튜터 호출 216건의 연결을 검증하였다. 손상된 tutor_evidence.json 대신 정상 UTF-8 추출 파일을 가명 처리했다.

테스터는 별도 전용 계정, 로컬 LiteLLM 및 백엔드 연결을 필요로 한다. ZIP 내부 README의 무료 모의 검증부터 수행할 수 있다. 실모델 실행은 비용 및 DB 기록을 생성한다. 원본 실험을 다시 실행하지 않고도 JSON과 분석 문서의 수치를 대조할 수 있다.

## 공개 저장소에 반영한 자료

- [code/aws_tutor_persona_tester_v2/api_client.py](code/aws_tutor_persona_tester_v2/api_client.py)
- [code/aws_tutor_persona_tester_v2/collect_traces.py](code/aws_tutor_persona_tester_v2/collect_traces.py)
- [code/aws_tutor_persona_tester_v2/cost_plan.py](code/aws_tutor_persona_tester_v2/cost_plan.py)
- [code/aws_tutor_persona_tester_v2/review_appeals.py](code/aws_tutor_persona_tester_v2/review_appeals.py)
- [code/aws_tutor_persona_tester_v2/run_personas.py](code/aws_tutor_persona_tester_v2/run_personas.py)
- [code/aws_tutor_persona_tester_v2/verify_appeal_status.py](code/aws_tutor_persona_tester_v2/verify_appeal_status.py)
- [code/aws_tutor_persona_tester_v2/verify_personas.py](code/aws_tutor_persona_tester_v2/verify_personas.py)
- [code/aws_tutor_persona_tester_v2/personas.json](code/aws_tutor_persona_tester_v2/personas.json)
- [code/aws_tutor_persona_tester_v2/README.md](code/aws_tutor_persona_tester_v2/README.md)
- [P01_result.json](P01_result.json) — IT 완전 초보
- [P02_result.json](P02_result.json) — AWS 자격증 준비생
- [P03_result.json](P03_result.json) — IT 숙련자
- [P04_result.json](P04_result.json) — 채점에 민감한 학생
- [P05_result.json](P05_result.json) — 규칙 위반 학생
- [tutor_evidence_anonymized.json](tutor_evidence_anonymized.json) — 가명화된 DB 추출 상세 근거
- [summary.json](summary.json) — 요약 집계

목록에 없는 원본은 비공개 보존 자료이다. 실행 코드 발췌에는 의존성 일부가 빠져 있을 수 있다.
