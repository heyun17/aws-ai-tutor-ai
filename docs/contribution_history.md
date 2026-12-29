# 개인 기여 이력 및 공개 범위

원본 개인 비공개 복제본 기준: `f70945db1b3f838c62b6f37d6918266465755e16`. 원본 252개 커밋 중 개인 계정 heyun17의 커밋 32개가 변경한 234개 경로를 파일별 이력과 Git blob SHA로 재검증했다.

| 분류 | 경로 수 |
|---|---:|
| 개인 단독 작성·변경 | 222 |
| 개인 제작 이후 팀원 기능 추가 (개인 마지막 버전) | 3 |
| README 공개용 재작성 | 1 |
| 공동 파일 개인 변경 기록 | 8 |

병합 커밋의 변경 파일 목록만으로 작성자를 판단하지 않았다. 단독 변경 222개는 마지막 개인 커밋의 blob SHA와 원본 main의 blob SHA가 모두 일치했다. 반영 시 외부 원문·모델·민감 기록 등 공개 제한 자료를 제외 또는 요약했다.

## 원본 개인 커밋 기록

다음은 원본 SHA와 메시지이다. 공개 저장소의 새 커밋에는 해당 원본 식별자를 남기며, 원본 SHA·작성 시각·부모 계보와 동일하다고 주장하지 않는다. 원본 전체 이력은 별도 비공개 저장소에 보존한다.

| 원본 SHA | 원본 작성 시각(UTC) | 설명 | 공개 커밋 |
|---|---|---|---|
| `8df64ba5ae53` | 2026-12-18T10:45:49Z | docs: DB 설계 결정 및 구축·검증 기록 (#7) | 별도 재구성 |
| `36ea83962f08` | 2026-12-21T05:28:02Z | feat: 공통 DB 스키마 및 인증 마이그레이션 통합 (#8) | 별도 재구성 |
| `adcc9b6082af` | 2026-12-21T09:32:53Z | feat: YOLO 브라우저 기반 착석 모니터링 및 Vision API 구현 (#26) | 별도 재구성 |
| `71a72da69ba2` | 2026-12-22T00:54:12Z | feat: add AWS SAA learning diagrams (#28) | 별도 재구성 |
| `4873795fc536` | 2026-12-22T01:14:45Z | fix: 학생 카메라 안내 및 드래그 없는 착석 위치 설정 (#30) | 별도 재구성 |
| `171913afd7d5` | 2026-12-22T02:12:52Z | fix: 모의시험 학생 화면에 자리 비움 경고 추가 (#36) | 별도 재구성 |
| `7f1a61f7b876` | 2026-12-22T06:18:17Z | [Docs] RAG 모델 비교 및 LangGraph 구현·통합 설계 (#48) | 후속 버전에 통합 |
| `1271a683f9dd` | 2026-12-22T11:46:23Z | [Feat] AI 튜터·서술형 채점·하네스/HITL 백엔드 통합 (#61) | 별도 재구성 |
| `a85b758ed2da` | 2026-12-23T00:54:36Z | feat: 경량 학습 범위 분류기 및 RAG 선판정 (#62) | 별도 재구성 |
| `d09f4eea5d77` | 2026-12-23T01:29:32Z | fix: 경량 학습 범위 분류기 v2.1 및 실제 Sol 평가 (#65) | 별도 재구성 |
| `1e94e863000a` | 2026-12-23T05:56:55Z | [Docs] AI 백엔드 운영 연동 및 구현·검증 결과 정리 (#75) | 별도 재구성 |
| `a26de918bfaa` | 2026-12-23T06:57:24Z | [Fix] 주제 지정 AI 문제 생성과 문제은행 조회 분리 (#78) | 별도 재구성 |
| `546b87467603` | 2026-12-23T07:21:11Z | feat(rag): add verified S3 Lambda content embedding processor (#79) | 별도 재구성 |
| `57c48f1bd5ba` | 2026-12-23T07:22:07Z | feat(ai): enable optional OpenTelemetry request tracing (#80) | 별도 재구성 |
| `d8b14861108f` | 2026-12-23T08:25:38Z | fix: 하네스 경계 사례 개선 및 주제별 문제 생성 출력 검증 보완 (#84) | 별도 재구성 |
| `a263da0c3b57` | 2026-12-23T08:59:37Z | docs(ai): record AWS official RAG ablation results (#86) | 별도 재구성 |
| `81f6c8aa1c26` | 2026-12-23T09:26:40Z | docs(ai): update operational validation and trace findings (#87) | 별도 재구성 |
| `91072f638dc7` | 2026-12-28T08:46:33Z | docs(data): expand learning content design and verification evidence | 별도 재구성 |
| `85fa7bd55cb9` | 2026-12-28T08:53:47Z | docs(db): consolidate common schema design and migration verification | 별도 재구성 |
| `05884cc7849f` | 2026-12-28T09:14:15Z | docs(ai): document RAG retrieval evaluation and archive experiment evidence | 별도 재구성 |
| `8c0276d309a5` | 2026-12-28T09:25:07Z | docs(ai): document LLM evaluation, routing and archive experiment evidence | 별도 재구성 |
| `1f3cbc0a7661` | 2026-12-28T09:47:24Z | docs(ai): consolidate harness and HITL design with evaluation evidence | 별도 재구성 |
| `d2e6adf65968` | 2026-12-28T09:56:30Z | docs(ai): consolidate LangGraph tutor workflow and MCP integration | 별도 재구성 |
| `9e628b9dace1` | 2026-12-28T11:07:16Z | docs(ai): document automatic embedding pipeline and deployment evidence | 별도 재구성 |
| `07a6782cf58e` | 2026-12-28T11:50:37Z | docs(ai): document OpenTelemetry observability and validation | 별도 재구성 |
| `1a9b30f3e151` | 2026-12-28T13:02:27Z | docs(ai): document persona integration evaluation and anonymized evidence | 별도 재구성 |
| `c7e3e1f1a0e0` | 2026-12-28T13:54:26Z | docs(vision): summarize browser seat monitoring design and benchmark validation | 별도 재구성 |
| `5a34fcaa7150` | 2026-12-28T14:08:31Z | docs(ai): expand topic quiz routing and operational validation | 별도 재구성 |
| `819bf6cd7af5` | 2026-12-28T14:27:58Z | docs(ai): summarize operational validation and troubleshooting | 별도 재구성 |
| `732159da0dd7` | 2026-12-28T14:47:12Z | docs: add project overview, technical documentation index and contributions | 후속 버전에 통합 |
| `da0075b2946c` | 2026-12-28T16:25:22Z | docs: add personal contributions and project retrospective | 별도 재구성 |
| `f70945db1b3f` | 2026-12-28T16:25:31Z | docs: complete README technical documentation index | 별도 재구성 |

[파일별 공개 처리 및 출처](publication_manifest.tsv) · [공동 파일 내 개인 변경](personal_integration_changes.md) · [제3자 라이선스 및 공개 제한](../THIRD_PARTY_NOTICES.md).

원본 커밋 32개 중 30개는 해당 커밋에 마지막 개인 변경이 있는 검토된 파일을 기준으로 별도 커밋을 구성했다. 나머지 2개는 후속 변경에 이미 포함되어 있어 SHA·메시지·작성 시각을 위 표에만 보존했다. 원본 중간 버전이나 팀원의 커밋은 그대로 복제하지 않았다.

2026-12-29 공개 범위 재검토: 자체 제작 문제은행 90문항을 포함한 원본 시드 SQL과 합성 학습자 결과 JSON 6개를 추가했다. 외부 자료 발췌문만 제한했으며 원본 커밋의 식별자는 파일별 공개 처리 기록에 유지한다.

2026-12-29 추가 공개 검토: 남은 원본 16개 중 12개를 검토하여 실험 당시 소스·재현용 자체 데이터·민감정보 및 외부 원문을 제외한 상세 결과를 추출했다. 다른 4개는 배포 ZIP, 이미 전부 추출한 페르소나 ZIP, 제3자 가중치 2개이다. 원본 ZIP 및 원문은 비공개 보존하며 공개 파생 파일은 [파일별 공개 처리 기록](publication_manifest.tsv)을 참조한다.
