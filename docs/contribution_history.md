# 개인 기여 이력 및 공개 범위

- 원본 비공개 개인 복제본 main: `f70945db1b3f838c62b6f37d6918266465755e16`
- 원본 이력 252개 커밋, 작성자 계정 heyun17의 커밋 32개.
- 해당 커밋의 변경 경로와 나머지 220개 커밋의 변경 경로를 대조하였다. 다른 작성자의 변경에도 포함된 경로는 공개 소스에서 보수적으로 제외했다. README는 공개 범위에 맞춰 별도 작성했다.
- 아래 SHA는 비공개 원본의 확인용 식별자이다. 공개 저장소에는 검토한 문서 및 요약 근거를 새 커밋으로 기록한다. 원본 커밋 SHA와 날짜·이력의 동일성을 주장하지 않는다.
- 공동 변경 파일은 기술 문서에서 개인 역할과 협업을 구분하여 기술했다. 원본 문제은행, 외부 문서 발췌·검색 문맥, 이벤트별 상세 로그, 바이너리 모델 및 ZIP은 미공개이다. 일부 검증 실행기는 안전하게 선별한 발췌이며 입력 자료와 의존성을 별도 준비해야 한다.

## 원본 기여 커밋

| SHA | 커밋 메시지 |
|---|---|
| `8df64ba5ae53` | docs: DB 설계 결정 및 구축·검증 기록 (#7) |
| `36ea83962f08` | feat: 공통 DB 스키마 및 인증 마이그레이션 통합 (#8) |
| `adcc9b6082af` | feat: YOLO 브라우저 기반 착석 모니터링 및 Vision API 구현 (#26) |
| `71a72da69ba2` | feat: add AWS SAA learning diagrams (#28) |
| `4873795fc536` | fix: 학생 카메라 안내 및 드래그 없는 착석 위치 설정 (#30) |
| `171913afd7d5` | fix: 모의시험 학생 화면에 자리 비움 경고 추가 (#36) |
| `7f1a61f7b876` | [Docs] RAG 모델 비교 및 LangGraph 구현·통합 설계 (#48) |
| `1271a683f9dd` | [Feat] AI 튜터·서술형 채점·하네스/HITL 백엔드 통합 (#61) |
| `a85b758ed2da` | feat: 경량 학습 범위 분류기 및 RAG 선판정 (#62) |
| `d09f4eea5d77` | fix: 경량 학습 범위 분류기 v2.1 및 실제 Sol 평가 (#65) |
| `1e94e863000a` | [Docs] AI 백엔드 운영 연동 및 구현·검증 결과 정리 (#75) |
| `a26de918bfaa` | [Fix] 주제 지정 AI 문제 생성과 문제은행 조회 분리 (#78) |
| `546b87467603` | feat(rag): add verified S3 Lambda content embedding processor (#79) |
| `57c48f1bd5ba` | feat(ai): enable optional OpenTelemetry request tracing (#80) |
| `d8b14861108f` | fix: 하네스 경계 사례 개선 및 주제별 문제 생성 출력 검증 보완 (#84) |
| `a263da0c3b57` | docs(ai): record AWS official RAG ablation results (#86) |
| `81f6c8aa1c26` | docs(ai): update operational validation and trace findings (#87) |
| `91072f638dc7` | docs(data): expand learning content design and verification evidence |
| `85fa7bd55cb9` | docs(db): consolidate common schema design and migration verification |
| `05884cc7849f` | docs(ai): document RAG retrieval evaluation and archive experiment evidence |
| `8c0276d309a5` | docs(ai): document LLM evaluation, routing and archive experiment evidence |
| `1f3cbc0a7661` | docs(ai): consolidate harness and HITL design with evaluation evidence |
| `d2e6adf65968` | docs(ai): consolidate LangGraph tutor workflow and MCP integration |
| `9e628b9dace1` | docs(ai): document automatic embedding pipeline and deployment evidence |
| `07a6782cf58e` | docs(ai): document OpenTelemetry observability and validation |
| `1a9b30f3e151` | docs(ai): document persona integration evaluation and anonymized evidence |
| `c7e3e1f1a0e0` | docs(vision): summarize browser seat monitoring design and benchmark validation |
| `5a34fcaa7150` | docs(ai): expand topic quiz routing and operational validation |
| `819bf6cd7af5` | docs(ai): summarize operational validation and troubleshooting |
| `732159da0dd7` | docs: add project overview, technical documentation index and contributions |
| `da0075b2946c` | docs: add personal contributions and project retrospective |
| `f70945db1b3f` | docs: complete README technical documentation index |

## 공개 파일 출처

원본 파일의 변경 경로 대조 결과 단독 변경 후보 155개를 확인했다. 현재 공개 범위는 기술 문서 및 요약 실험 결과이며 코드의 공개는 별도 검토 대상이다.
