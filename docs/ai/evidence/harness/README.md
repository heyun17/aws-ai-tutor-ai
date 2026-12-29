# 하네스·HITL 실험 근거 자료

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.
2026-12-22~23 실행 자료. ZIP은 당시 실험 소스 스냅샷, JSON은 사용자가 보관한 실제 모델 평가 원본이다.

| 파일 | 내용 |
|---|---|
| aws_tutor_harness_policy_v2.zip | 초기 정책/서술형·HITL 프로토타입 및 실험 실행기 |
| guardrail_results.json / guardrail_results_v2.json | 20건 최초/수정 가드레일 판정 |
| essay_results.json | 서술형 40건 최초 결과 |
| scope_live_eval_v2.zip / scope_live_results.json | 범위 분류기 v2 및 실제 Sol 60건 평가 |
| aws_tutor_harness_boundary_eval.zip / boundary_results.json | 경계 60건 초기 57/60·HITL 29/30 |
| aws_tutor_harness_boundary_eval_v2.zip / boundary_results_v2_complete.json | 경계 60건 최종 60/60·HITL 30/30 |

최종 결과 원본 파일명은 boundary_results_v2_2313642f-57db-4318-ae30-5405b147d807.json이며 식별하기 쉽게 파일명만 변경하였다. 29건의 미완료 중간 저장본은 제외했다. v2.1 범위 분류기의 결과는 v2 원본 Sol 응답을 재사용한 계산이므로 별도 독립 실행 결과로 저장하지 않았다.

각 ZIP 내 README/실행기를 참조한다. 실제 모델 호출 시 비용이 발생하며 환경변수로 인증 정보를 설정한다. 원문에 포함된 공개 AWS 예시 식별자, .invalid 합성 이메일, 가짜 전화번호·비밀문자·개인키 시작 표식은 차단 검증용 fixture이며 실제 인증정보가 아니다. 테스트 DB 암호는 실행 시 임의 생성한다. 실제 비밀값/개인정보 패턴 검사 후 원본 ZIP 및 결과 본문을 변경하지 않았다. 전체 운영 데이터나 학생 기록은 포함하지 않는다.

상위 [설계 및 평가 문서](../../harness_hitl_design.md).

## 공개 저장소에 반영한 자료

- [essay_results.json](essay_results.json)
- [scope_live_results.json](scope_live_results.json)
- [guardrail_results_v2.json](guardrail_results_v2.json)
- [boundary_results.json](boundary_results.json)
- [guardrail_results.json](guardrail_results.json)
- [boundary_results_v2_complete.json](boundary_results_v2_complete.json)
- [code/aws_tutor_harness_boundary_eval/evaluate.py](code/aws_tutor_harness_boundary_eval/evaluate.py)
- [code/aws_tutor_harness_boundary_eval/config.yaml](code/aws_tutor_harness_boundary_eval/config.yaml)
- [code/aws_tutor_harness_boundary_eval_v2/evaluate.py](code/aws_tutor_harness_boundary_eval_v2/evaluate.py)
- [code/aws_tutor_harness_boundary_eval_v2/config.yaml](code/aws_tutor_harness_boundary_eval_v2/config.yaml)
- [code/aws_tutor_harness_policy_v2/evaluate_guardrails.py](code/aws_tutor_harness_policy_v2/evaluate_guardrails.py)
- [code/aws_tutor_harness_policy_v2/evaluate_essay_quality.py](code/aws_tutor_harness_policy_v2/evaluate_essay_quality.py)
- [code/scope_live_eval_v2/evaluate_scope.py](code/scope_live_eval_v2/evaluate_scope.py)
- [code/scope_live_eval_v2/scope_eval_cases.json](code/scope_live_eval_v2/scope_eval_cases.json)
- [summary.json](summary.json)

목록에 없는 원본은 비공개 보존 자료이다. 실행 코드 발췌에는 원본 질문 데이터나 의존성 일부가 빠져 있을 수 있다.
