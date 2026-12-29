AWS Tutor 경량 학습 범위 분류기 — 실제 Sol 평가

1. ZIP 압축 해제, PowerShell을 해당 폴더에서 열기.
2. scope_eval_cases.json의 정답(expected)을 확인. 60건 (학습 관련 30 / 무관 30).
3. 이전에 사용한 LiteLLM 로컬 서버(127.0.0.1:4000)를 실행.
   현재 PowerShell에 같은 서버의 LITELLM_MASTER_KEY와 LITELLM_URL 환경변수가 설정되어 있어야 함.
   기존 API 키는 공개하지 말 것.
4. 무료 사전 검증:
   python -X utf8 evaluate_scope.py --dry-run
5. 실제 Sol 평가(60회 유료 호출):
   python -X utf8 evaluate_scope.py --confirm-reviewed
6. 결과 scope_live_results.json을 전달.
   오류 시 자동 재시도하지 않고 중단. 완료된 호출은 저장됨.
   원인 해결 후 재개: python -X utf8 evaluate_scope.py --confirm-reviewed --resume

비교 대상: 모든 질문에 Sol 사전 판정 vs 로컬 3분류 이후 불확실만 Sol.
Sol을 60번만 호출하고 동일 결과를 하이브리드 경로에 재사용.
판정 모델의 실제 보고 토큰으로 비용 계산. 기본 단가($2/$10 per million)는
프로젝트 12/20 문서 기준이며 실제 청구액이 아님. 운영 단가가 다르면
--input-per-million / --output-per-million 옵션으로 명시.
전체 RAG, 임베딩, 답변 생성, 기존 보안 하네스 비용은 포함하지 않음.
실제 사용자 트래픽 절감률로 일반화하지 말 것.
