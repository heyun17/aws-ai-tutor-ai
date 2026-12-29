# 공동 파일 내 개인 변경 기록

팀원 소스의 전체 복제는 하지 않았다. 다음 내용은 개인 작성 커밋에서 추가한 부분과 변경 목적만 기록한다. 전체 코드는 비공개 원본에 보존한다.

## `backend/alembic/env.py`

- 원본 `36ea83962f08` — feat: 공통 DB 스키마 및 인증 마이그레이션 통합 (#8) (1줄 추가, 0줄 삭제).

```text
from app.database import models
```

- 원본 `1271a683f9dd` — [Feat] AI 튜터·서술형 채점·하네스/HITL 백엔드 통합 (#61) (13줄 추가, 0줄 삭제).

```text
# LangGraph owns these exact public tables and tracks DDL in checkpoint_migrations.
# Do not treat them as missing application ORM tables during Alembic autogenerate.
_CHECKPOINTER_TABLES = frozenset({
    "checkpoint_migrations", "checkpoints", "checkpoint_blobs", "checkpoint_writes",
})

def include_name(name, type_, parent_names):
    if type_ == "table" and parent_names.get("schema_name") is None:
        return name not in _CHECKPOINTER_TABLES
    return True

        include_name=include_name,
            include_name=include_name,
```

## `backend/requirements.txt`

- 원본 `36ea83962f08` — feat: 공통 DB 스키마 및 인증 마이그레이션 통합 (#8) (1줄 추가, 0줄 삭제).

```text
pgvector>=0.5,<1
```

- 원본 `1271a683f9dd` — [Feat] AI 튜터·서술형 채점·하네스/HITL 백엔드 통합 (#61) (5줄 추가, 0줄 삭제).

```text
langgraph>=1,<2
httpx>=0.28,<1
langgraph-checkpoint-postgres>=3,<4
boto3>=1.35,<2
mcp>=1.20,<2
```

- 원본 `57c48f1bd5ba` — feat(ai): enable optional OpenTelemetry request tracing (#80) (2줄 추가, 0줄 삭제).

```text
opentelemetry-sdk>=1.30,<2
opentelemetry-exporter-otlp-proto-http>=1.30,<2
```

## `backend/app/main.py`

- 원본 `adcc9b6082af` — feat: YOLO 브라우저 기반 착석 모니터링 및 Vision API 구현 (#26) (3줄 추가, 0줄 삭제).

```text
# Vision integration
from app.vision.router import router as vision_router
app.include_router(vision_router)
```

- 원본 `1271a683f9dd` — [Feat] AI 튜터·서술형 채점·하네스/HITL 백엔드 통합 (#61) (7줄 추가, 0줄 삭제).

```text

# AI essay issuance and grading (learner practice, not mock exam)
from app.ai.router import router as ai_router
app.include_router(ai_router)

from app.ai.appeal_router import router as appeal_router
app.include_router(appeal_router)
```

## `frontend/package.json`

- 원본 `adcc9b6082af` — feat: YOLO 브라우저 기반 착석 모니터링 및 Vision API 구현 (#26) (1줄 추가, 0줄 삭제).

```text
    "onnxruntime-web": "^1.31.1",
```

## `frontend/nginx.conf`

- 원본 `adcc9b6082af` — feat: YOLO 브라우저 기반 착석 모니터링 및 Vision API 구현 (#26) (3줄 추가, 0줄 삭제).

```text
    add_header Cross-Origin-Opener-Policy same-origin always;
    add_header Cross-Origin-Embedder-Policy require-corp always;
```

## `frontend/package-lock.json`

- 원본 `adcc9b6082af` — feat: YOLO 브라우저 기반 착석 모니터링 및 Vision API 구현 (#26) (140줄 추가, 0줄 삭제).

```text
"onnxruntime-web": "^1.31.1" // generated lockfile dependencies excluded
```

## `frontend/vite.config.js`

- 원본 `adcc9b6082af` — feat: YOLO 브라우저 기반 착석 모니터링 및 Vision API 구현 (#26) (32줄 추가, 2줄 삭제).

```text
﻿import { defineConfig } from 'vite'
const headers = {
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Embedder-Policy': 'require-corp',
  'Cache-Control': 'no-store'
}

function installVisionHeaders(server) {
  server.middlewares.use((req, res, next) => {
    const url = req.url?.split('?')[0] || ''
    if (!url.startsWith('/api/') && !url.startsWith('/__dev/')) {
      for (const [key, value] of Object.entries(headers)) {
        res.setHeader(key, value)
      }
    }
    next()
  })
}

  plugins: [
    react(),
    {
      name: 'vision-isolation-headers',
      configureServer: installVisionHeaders,
      configurePreviewServer: installVisionHeaders
    }
  ],
  worker: { format: 'es' },
  preview: {
    headers
  },
    headers,
```

## `frontend/src/learner/ExamPage.jsx`

- 원본 `4873795fc536` — fix: 학생 카메라 안내 및 드래그 없는 착석 위치 설정 (#30) (4줄 추가, 3줄 삭제).

```text
            시작하기 전에 카메라를 허용하고 평소 시험을 보는 자세로 앉은 뒤, 카메라 화면 아래의 현재 착석 위치 설정 버튼을 눌러 주세요.
            시험을 시작하면 착석 위치를 변경할 수 없습니다.
            <span className="small mute">카메라에서 착석 위치 설정을 완료하면 시작할 수 있습니다.</span>
```

