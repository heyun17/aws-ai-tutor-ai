AWS Tutor — 최신 하네스 경계 사례 실제 Sol 평가
Source: MAIN_COMMIT.txt (PR #78, #79, #80 이후 main snapshot + candidate changes in policy.py, runtime_harness.py, decisions.py; not merged)
60건 = 기존 20건 + 신규 경계 40건 (정상 30 / 차단 30).
runtime_harness, policy, credential_intent, scope_classifier and route function are copied from main.
The test loads the exact route function without initializing graph/MCP dependencies.
No RAG, embeddings, learner answer generation, DB or production network calls.
All questions and output are synthetic; AWS public sample identifier only, no production credentials.
Runtime input/pre-RAG/practice/output gates are evaluated at their respective stages.
This is not an end-to-end tutor answer or exam state database integration test.
Legacy HITL 20 + credential_request HITL 10 are separate labelled hypothetical event evaluations.
Expected labels are not sent to the model. Local dry-run stops at the first semantic model call.
Candidate fixes: exact AWS documented public AccessKeyId exception; Bearer token parsing; output practice context; HITL login ID/credential disclosure guidance. Baseline 57/60 (3 false blocks), old HITL 20/20, credential HITL 9/10.
The mock all-case check used fixed expected decisions for transport-path testing only, not AI accuracy.

PowerShell (Python 3.12, standard library only):
  python -X utf8 verify_boundary_policy.py
  python -X utf8 evaluate.py --dry-run
  python -X utf8 evaluate.py --confirm-reviewed

Use your existing loopback LiteLLM proxy: LITELLM_URL http://127.0.0.1:4000 (or /v1)
and LITELLM_MASTER_KEY from the same active proxy session (do not paste into chat).
If proxy is not running, use the included config.yaml in the proxy window
with OPENAI_API_KEY and LITELLM_MASTER_KEY set, then:
  litellm --config config.yaml --host 127.0.0.1 --port 4000
The evaluator never prints keys or raw model errors, refuses to send detected secret payloads,
does not auto-retry failures, and saves completed cases to boundary_results_v2.json.
Resume an interrupted run with:
  python -X utf8 evaluate.py --confirm-reviewed --resume
Prices are estimated using project standard Sol input $2 / output $10 per million tokens.
Override with --input-per-million and --output-per-million if rates differ.
No cache discount or failure charges included; actual bill may differ.
