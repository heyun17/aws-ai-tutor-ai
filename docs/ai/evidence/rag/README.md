# RAG 실험 근거 자료 (2026-12-18~24)

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.

작성 및 실험: 박혜윤. 2026-12-28 개인 비공개 저장소에 보존.
상위 문서: [RAG 설계 및 검색 성능 평가 보고서](../../rag_retrieval_design.md).

## 자료 구성

- [embedding_benchmark](embedding_benchmark/): Bedrock 임베딩 비교 코드, 실행 스크립트, 의존성, 모델별 90개 질의 상세 결과 및 집계. v3 접근 실패 기록도 유지.
- [chunk_benchmark](chunk_benchmark/): 청킹 비교 코드, 실행 스크립트, 90개 질의의 비교 상세 결과 및 집계.
- [aws_tutor_rag_official_ablation](aws_tutor_rag_official_ablation/): 공식 문서 추가 효과 비교 실행 코드, 평가 문항, 프롬프트, 모의 검증 코드, 실제 20문항 결과 공개 검증본 JSON. 원본 README는 실험 실행 전 작성되어 실제 결과 대기로 표기되어 있으나, 함께 보존한 JSON은 complete=true이다.

## 보존·검토 범위

- 첨부된 ZIP 3개에서 코드와 결과를 추출해 보존했다. 실제 비교 실행 결과 JSON과 지표는 그대로 유지했다.
- 두 PowerShell 실행 스크립트의 로컬 DB 평문 접속 문자열만 제거했다. 실행 전 BENCHMARK_DATABASE_URL을 로컬 테스트 DB의 접속 문자열로 설정해야 한다. 키나 비밀번호를 Git에 기록하지 않는다.
- Titan/Cohere 벡터 캐시 3개는 재생성 가능한 중간 산출물이므로 제외했다. 기존 캐시는 외부 원본 ZIP에 보관한다. 캐시 없이 재실행 시 Bedrock 호출 및 비용이 발생한다.
- 원본 공식 문서 JSON에는 평가에 실제 제공한 외부 문서 발췌와 인용이 포함되어 비공개로 보존한다. 공개 상세 검증본은 외부 문서 본문 58개와 직접 인용 7개 필드만 생략했다. 검색 순서·점수·출처 URL·질문·튜터 응답·평가 사유 및 수치를 유지했다. 문맥 길이 집계는 원본 실험 기준이다.
- 운영 DB나 서비스에 대한 추가 실행은 하지 않았다. 원본 결과 재집계 및 정적 검토만 수행했다.

## 실행 순서

1. 로컬 개발 DB의 v9.4 데이터(50개 콘텐츠, 90개 고정 문제, 174개 연결)와 AWS 인증을 준비한다.
2. embedding_benchmark 폴더에서 run.ps1을 실행한다. Cohere v4 캐시가 생성된다.
3. chunk_benchmark 폴더에서 run.ps1을 실행한다. 앞 단계의 Cohere v4 캐시와 가상환경을 이용한다.
4. 공식 문서 비교는 해당 폴더의 README.txt의 로컬 DB/모델 조건을 따른다. verify.py와 --dry-run으로 우선 검증한 뒤 실제 실행을 별도로 결정한다.

실험 파일들은 보존용이다. 재실행 시 같은 results 파일이 갱신될 수 있으므로 원본 사본을 별도 보관하고 운영이 아닌 독립 DB에서 실행한다.

## 공개 저장소에 반영한 자료

- [aws_tutor_rag_official_ablation/README.txt](aws_tutor_rag_official_ablation/README.txt)
- [aws_tutor_rag_official_ablation/cases.json](aws_tutor_rag_official_ablation/cases.json)
- [aws_tutor_rag_official_ablation/evaluate.py](aws_tutor_rag_official_ablation/evaluate.py)
- [aws_tutor_rag_official_ablation/clip.py](aws_tutor_rag_official_ablation/clip.py)
- [aws_tutor_rag_official_ablation/local_docs.py](aws_tutor_rag_official_ablation/local_docs.py)
- [aws_tutor_rag_official_ablation/tutor_prompt.txt](aws_tutor_rag_official_ablation/tutor_prompt.txt)
- [embedding_benchmark/results/summary.json](embedding_benchmark/results/summary.json)
- [embedding_benchmark/results/cohere-v3.json](embedding_benchmark/results/cohere-v3.json)
- [embedding_benchmark/results/cohere-v4.json](embedding_benchmark/results/cohere-v4.json)
- [chunk_benchmark/compare.py](chunk_benchmark/compare.py)
- [chunk_benchmark/results/details.json](chunk_benchmark/results/details.json)
- [chunk_benchmark/results/summary.json](chunk_benchmark/results/summary.json)
- [embedding_benchmark/run.ps1](embedding_benchmark/run.ps1)
- [aws_tutor_rag_official_ablation/verify.py](aws_tutor_rag_official_ablation/verify.py)
- [embedding_benchmark/requirements.txt](embedding_benchmark/requirements.txt)
- [embedding_benchmark/benchmark.py](embedding_benchmark/benchmark.py)
- [chunk_benchmark/run.ps1](chunk_benchmark/run.ps1)
- [embedding_benchmark/results/titan-v2.json](embedding_benchmark/results/titan-v2.json)
- [aws_tutor_rag_official_ablation/summary.json](aws_tutor_rag_official_ablation/summary.json)
- [20문항 실측 상세 검증본 (외부 원문 제외)](aws_tutor_rag_official_ablation/aws-tutor-rag-ablation-1798015541_public.json)

목록에 없는 원본은 비공개 보존 자료이다. 실행 코드 발췌에는 원본 질문 데이터나 의존성 일부가 빠져 있을 수 있다.
