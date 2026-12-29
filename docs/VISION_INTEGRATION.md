# YOLO 좌석 모니터링 연동 명세

> 공개용 기술 기록: 본문은 당시 원본 프로젝트의 실험 조건 및 결과를 설명한다. 공동 작성 전체 파일, 모델 가중치·배포 ZIP 및 재배포 제한 외부 원문은 제외 또는 공개용으로 요약했다. 전체 서비스 실행용 저장소가 아니다.

## 1. 문서 목적

AWS AI Tutor의 브라우저 기반 YOLO 좌석 모니터링 기능을 LMS 시험 화면, 백엔드 API 및 관리자 대시보드에 통합하기 위한 연동 기준을 정의한다.

YOLO 추론은 응시자 브라우저에서 수행하며, 서버에는 영상이나 이미지가 아닌 착석 상태 및 운영 지표만 전송한다.

## 2. 구현 현황

| 구성 요소 | 구현 상태 |
|---|---|
| YOLO26n FP32 ONNX 모델 | 완료 |
| 브라우저 WASM 추론 | 완료 |
| React SeatMonitor 컴포넌트 | 완료 |
| 좌석 ROI 설정 | 완료 |
| 착석·부재 상태 판정 | 완료 |
| Vision Heartbeat 및 이벤트 전송 | 완료 |
| 인증 기반 Vision API | 완료 |
| PostgreSQL 상태 저장 및 정리 | 완료 |
| 연결 장애 및 추론 장애 판정 | 완료 |
| 실제 LMS 시험 화면 연동 | 통합 필요 |
| 관리자 대시보드 연동 | 통합 필요 |
| AWS 운영 환경 검증 | 검증 필요 |

브라우저 추론과 Vision API의 독립 연동 테스트를 완료하였다. 실제 LMS 및 관리자 화면에서의 통합 검증은 별도로 수행한다.

## 3. 담당자별 연동 범위

| 담당자 | 담당 범위 |
|---|---|
| 혜윤님 | YOLO 모델, 브라우저 추론, SeatMonitor, Vision API, 상태 판정 및 연동 지원 |
| 프론트엔드 담당자 | LMS 시험 화면, 시험 시작·종료, 시험 화면 Heartbeat, SeatMonitor 연결 |
| 인프라 담당자 | 관리자 모니터링 화면, 모델 성능 비교 표시, HTTPS 및 운영 환경 구성 |

## 4. 시스템 구성

```text
응시자 브라우저
 ├── LMS 시험 화면
 │    └── Screen Heartbeat
 │
 └── SeatMonitor
      ├── Webcam
      ├── Web Worker
      ├── ONNX Runtime Web / WASM
      ├── YOLO26n FP32
      ├── ROI 기반 상태 판정
      ├── Vision Heartbeat
      └── Vision Events
              │
              ▼
          FastAPI
              │
              ▼
          PostgreSQL
              │
              ▼
       관리자 대시보드
```

Screen Heartbeat와 Vision Heartbeat는 독립적으로 관리한다.

시험 화면이 정상적으로 동작하더라도 카메라 또는 추론 기능에 장애가 발생할 수 있으므로 두 신호를 구분한다.

## 5. 프론트엔드 구성

### 5.1 파일 위치

```text
frontend/
├── public/models/
│   └── yolo26n.onnx
└── src/learner/vision/
    ├── SeatMonitor.jsx
    ├── camera.js
    ├── core.js
    ├── detector.worker.js
    ├── reporter.js
    └── vision.css
```

### 5.2 주요 파일 역할

| 파일 | 역할 |
|---|---|
| SeatMonitor.jsx | 카메라 미리보기, ROI 설정, 상태 표시, 시험 생명주기 연동 |
| camera.js | 카메라 및 Worker 실행·종료·복구 |
| core.js | 이미지 전처리, YOLO 후처리, ROI 판정, 상태 및 성능 지표 계산 |
| detector.worker.js | ONNX 모델 로딩 및 비동기 추론 |
| reporter.js | Heartbeat, 상태 변경 이벤트, 인증 및 재시도 |
| vision.css | 모니터링 컴포넌트 스타일 |

### 5.3 의존성

- React
- Vite
- ONNX Runtime Web 1.31.1
- Web Worker
- OffscreenCanvas
- MediaDevices API

별도의 Python YOLO 프로세스는 운영 환경에서 실행하지 않는다.

## 6. LMS 시험 화면 연동

**연동 담당: 프론트엔드 담당자**

### 6.1 SeatMonitor 사용 방법

```jsx
import { SeatMonitor } from './vision/SeatMonitor.jsx';

<SeatMonitor
  enabled={visionEnabled}
  examSessionId={examId}
  csrfToken={csrfToken}
  onReadyChange={setVisionReady}
  onStatusChange={setVisionStatus}
  onConnectionChange={setVisionConnection}
/>
```

위 코드는 연동 예시이며 실제 import 경로 및 상태 변수명은 LMS 화면의 파일 구조에 맞게 조정한다.

### 6.2 컴포넌트 인터페이스

| Prop | 설명 |
|---|---|
| enabled | 카메라 및 추론 기능 활성화 여부 |
| examSessionId | 서버에서 발급한 시험 세션 UUID |
| csrfToken | 기존 인증 시스템에서 발급한 CSRF 토큰 |
| model | 선택적 모델 설정. 기본값은 YOLO26n FP32 |
| transport | 테스트용 전송 함수. 운영 환경에서는 기본값 사용 |
| onReadyChange | 시험 시작 준비 여부 전달 |
| onStatusChange | 현재 착석 상태 및 추론 지표 전달 |
| onConnectionChange | Vision API 연결 상태 전달 |

### 6.3 시험 시작 전

1. 시험 준비 화면에 SeatMonitor를 표시한다.
2. `enabled=true`, `examSessionId=null`로 설정한다.
3. 응시자가 카메라 접근을 허용한다.
4. YOLO 모델을 로딩하고 추론을 시작한다.
5. 응시자가 평소 착석 자세에서 `현재 착석 위치 설정` 버튼을 누른다. 최근 프레임에 사람이 한 명만 검출되면 검출 박스의 가로·세로 길이 각각 20%를 각 방향으로 여유 있게 확장하고 화면 경계에 맞춰 고정 ROI를 지정한다. 사람 미검출 또는 여러 명 검출 시에는 설정하지 않는다. 시험 시작 전에는 버튼으로 재설정할 수 있다.
6. 다음 추론에서 ROI 내부 사람이 탐지되면 `onReadyChange(true)`가 전달된다.
7. LMS 시험 시작 버튼을 활성화한다.

준비 단계에서는 시험 세션이 생성되지 않았으므로 Vision API에 상태를 전송하지 않는다.

### 6.4 시험 시작

기존 LMS 시험 시작 API를 호출한다.

```http
POST /api/v1/exams/start
```

응답으로 받은 `exam_id`를 SeatMonitor의 `examSessionId`에 전달한다.

```jsx
setExamId(response.exam_id);
```

`exam_id`와 Vision API의 `exam_session_id`는 동일한 시험 세션 UUID를 의미한다.

시험 세션이 연결되면 다음 동작을 수행한다.

- Vision Heartbeat 시작
- 최초 상태 전송
- 상태 변경 이벤트 전송
- ROI 변경 제한
- 기존 카메라 및 추론 작업 유지

### 6.5 시험 진행 중

LMS는 기존 시험 화면 Heartbeat를 유지한다.

```http
POST /api/v1/exams/{exam_id}/heartbeat
```

SeatMonitor는 별도로 Vision Heartbeat와 상태 변경 이벤트를 전송한다.

시험 중 카메라 오류, 자리 비움 또는 Vision 연결 장애가 발생하더라도 해당 상태를 자동 감점이나 자동 시험 종료의 근거로 사용하지 않는다.

### 6.6 시험 제출 및 종료

기존 시험 제출 API를 호출한다.

```http
POST /api/v1/exams/{exam_id}/submit
```

시험 제출이 성공하면 LMS 화면에서 다음 상태를 적용한다.

```jsx
setVisionEnabled(false);
setExamId(null);
```

SeatMonitor는 카메라 스트림, Web Worker 및 상태 전송 작업을 종료한다.

서버는 시험 세션의 `ended_at` 기록에 따라 실시간 Vision 상태를 정리한다.

컴포넌트가 언마운트되는 경우에도 카메라 및 추론 작업을 종료한다.

SeatMonitor 자체의 종료 기능은 구현되어 있다. 실제 시험 제출 성공 시점에 `enabled=false` 및 `examSessionId=null`을 전달하는 처리는 프론트엔드 담당자의 LMS 시험 화면에서 연동해야 한다.

## 7. 브라우저 상태 판정

### 7.1 기본 설정

| 항목 | 설정 |
|---|---|
| 운영 모델 | YOLO26n FP32 ONNX |
| 모델 버전 식별자 | yolo26n-fp32 |
| 입력 해상도 | 640 × 640 |
| 목표 추론 속도 | 5FPS |
| 추론 목표 주기 | 200ms |
| Confidence Threshold | 0.25 |
| NMS IoU Threshold | 0.45 |
| 탐지 클래스 | Person, Class ID 0 |
| 부재 확정 시간 | 연속 미탐지 10초 |
| 추론 샘플 연속성 기준 | 2초 |
| 추론 장애 판정 | 15초 |
| Vision Heartbeat | 10초 |
| 전송 재시도 간격 | 2초 |

브라우저 후처리의 NMS IoU Threshold는 0.45이며, Python FP32·INT8 양자화 평가의 0.7과 구분한다.

### 7.2 착석 판정

YOLO가 탐지한 사람 바운딩 박스의 중심점이 설정된 ROI 내부에 존재하면 착석으로 판정한다.

사람이 일시적으로 탐지되지 않더라도 즉시 자리 비움으로 변경하지 않는다.

연속 미탐지 시간이 10초에 도달하면 `away` 상태로 변경한다.

ROI 내부 사람이 다시 탐지되면 즉시 `present` 상태로 복귀한다.

추론 샘플 간격이 2초를 초과하면 기존 연속 미탐지 시간을 초기화하고 상태를 다시 판정한다. 브라우저 탭 중단이나 추론 지연으로 인해 관측하지 못한 시간을 자리 비움 시간으로 잘못 누적하는 것을 방지하기 위한 처리이다.

카메라 입력이 중단된 경우에도 기존 연속 미탐지 시간을 초기화한다.

### 7.3 연결 상태 콜백

| 상태 | 의미 |
|---|---|
| idle | 시험 세션 미연결 또는 기능 비활성화 |
| connecting | Vision API 최초 연결 중 |
| connected | 상태 전송 성공 |
| retrying | 전송 실패 후 재시도 중 |

연결 상태는 YOLO 착석 판정과 별도로 관리한다. 학생 화면에는 카메라 미리보기, 준비 상태, 연결 이상 안내만 표시한다. FPS와 confidence 등 서버 전송 지표 및 관리자 조회 API는 그대로 유지한다. 지연 시간, WASM 스레드, 모델 출력 등 테스트 진단 지표는 학생 UI에 표시하지 않는다.

## 8. Vision API

### 8.1 API 목록

| Method | Endpoint | 권한 |
|---|---|---|
| POST | `/api/v1/vision/heartbeat` | student |
| POST | `/api/v1/vision/events` | student |
| GET | `/api/v1/admin/vision/status` | admin |

### 8.2 인증

기존 JWT 기반 HttpOnly 세션 쿠키 인증을 사용한다.

- 별도의 Vision 전용 Bearer 토큰을 발급하지 않는다.
- 기존 로그인 세션을 사용한다.
- POST 요청에는 `X-CSRF-Token` 헤더를 포함한다.
- 브라우저 요청은 동일 출처의 `/api/v1` 경로를 사용한다.
- 응시자는 본인의 활성 시험 세션에 대해서만 상태를 전송할 수 있다.
- 관리자 상태 조회 API는 admin 권한을 요구한다.

### 8.3 Heartbeat 및 이벤트 요청

두 POST API는 동일한 데이터 구조를 사용한다.

```json
{
  "exam_session_id": "550e8400-e29b-41d4-a716-446655440000",
  "state": "present",
  "model_version": "yolo26n-fp32",
  "fps": 4.94,
  "last_inference_at": "2026-12-21T05:00:00Z",
  "sent_at": "2026-12-21T05:00:00Z",
  "confidence": 0.91
}
```

### 8.4 요청 필드

| 필드 | 자료형 | 필수 여부 | 검증 조건 및 설명 |
|---|---|---|---|
| exam_session_id | UUID | 필수 | 시험 세션 식별자 |
| state | string | 필수 | 허용된 착석 또는 장애 상태 |
| model_version | string | 필수 | 1~100자, 공백만으로 구성 불가 |
| fps | number | 필수 | 0~1000 범위의 유한한 숫자 |
| last_inference_at | datetime / null | 필수 | 마지막 추론 시각, null 허용 |
| sent_at | datetime | 필수 | 메시지 전송 시각 |
| confidence | number / null | 선택 | 0~1 범위의 유한한 숫자, null 허용 |

시간 필드는 시간대 정보가 포함된 ISO 8601 형식을 사용한다.

`last_inference_at`은 필수 필드이지만 추론 결과가 없는 경우 null을 허용한다.

`fps`와 `confidence`는 숫자 형식으로 전달하며 숫자 문자열은 허용하지 않는다.

정의되지 않은 추가 필드는 허용하지 않는다.

### 8.5 클라이언트 전송 가능 상태

- `present`
- `away`
- `camera_error`
- `inference_error`

`disconnected`는 서버에서 판정하므로 클라이언트가 직접 전송하지 않는다.

### 8.6 정상 응답

```json
{
  "exam_session_id": "550e8400-e29b-41d4-a716-446655440000",
  "state": "present",
  "color": "blue",
  "ready": true
}
```

응답의 `state`는 서버가 Screen Heartbeat, Vision Heartbeat 및 추론 상태를 종합하여 판정한 유효 상태이다.

서버 응답의 `ready`는 유효 상태가 `present`인 경우 true이다. SeatMonitor의 시험 시작 전 준비 상태 콜백인 `onReadyChange`와는 별도의 값이다.

### 8.7 주요 오류 처리

| HTTP 상태 | 의미 |
|---|---|
| 401 | 유효한 인증 세션 없음 |
| 403 | 권한, CSRF 또는 시험 소유권 검증 실패 |
| 409 | 종료되었거나 활성 상태가 아닌 시험 세션 |
| 422 | 요청 데이터 또는 시간 정보 검증 실패 |

존재하지 않는 시험 세션에 대한 접근도 시험 소유권 검증 실패로 처리한다.

### 8.8 전송 정책

- Vision Heartbeat: 10초 주기로 전송
- 상태 변경: 즉시 이벤트 전송 시도
- HTTP 요청 제한 시간: 5초
- 전송 실패: 2초 재시도 대기 적용
- 동시 전송 요청: 최대 1개
- 재시도 시 최신 상태 사용
- 실패한 과거 상태를 무제한 적재하지 않음

기존 요청이 처리 중이거나 재시도 대기 상태인 경우 최신 상태를 보관하고 전송 가능한 시점에 처리한다.

영상, 이미지, 바운딩 박스 좌표 및 ROI 좌표는 서버에 전송하지 않는다.

## 9. 백엔드 연동

### 9.1 파일 위치

```text
backend/app/vision/
├── __init__.py
├── router.py
└── service.py
```

Vision Router는 기존 FastAPI 애플리케이션에 등록되어 있다.

### 9.2 Screen Heartbeat 연동

**연동 담당: 프론트엔드 담당자**

LMS의 시험 화면 Heartbeat 처리 과정에서 다음 함수를 호출한다.

```python
from app.vision.router import record_screen_heartbeat

record_screen_heartbeat(db, exam_id, user_id)
```

해당 함수는 시험 소유권과 활성 상태를 검증하고 `screen_received_at`을 갱신한다.

함수 내부에서 DB 트랜잭션을 커밋하므로 LMS의 기존 트랜잭션 처리 순서와 충돌하지 않도록 통합해야 한다.

해당 함수는 기존 LMS Heartbeat API에서 호출하기 위한 내부 연동 함수이며, 별도의 공개 시험 API를 생성하지 않는다.

Vision Heartbeat 처리에서는 `vision_received_at`을 갱신한다.

Screen Heartbeat가 Vision Heartbeat를 대신 갱신하거나 그 반대의 동작을 수행해서는 안 된다.

### 9.3 상태 수신 검증

서버는 다음 항목을 검증한다.

- 로그인 세션 및 사용자 권한
- 시험 세션 소유권
- 시험 활성 상태
- 요청 데이터 형식
- 전송 시각 유효성
- 마지막 추론 시각 유효성

활성 시험은 다음 조건을 모두 충족해야 한다.

- `started_at`이 기록되어 있음
- `ended_at`이 null임
- `expires_at`이 null이거나 현재 시각보다 미래임

전송 시각이 서버 시각보다 30초를 초과하여 오래되었거나 5초를 초과하여 미래인 경우 허용하지 않는다.

마지막 추론 시각이 전송 시각보다 미래인 요청도 허용하지 않는다.

기존에 처리한 메시지보다 새로운 전송 시각을 가진 메시지만 상태 갱신에 사용한다.

동일하거나 오래된 전송 시각을 가진 유효 요청은 최신 수신값을 덮어쓰지 않으며, 현재 서버 유효 상태를 반환한다.

## 10. 서버 상태 판정

### 10.1 판정 우선순위

서버는 다음 순서로 유효 상태를 판정한다.

1. Screen 또는 Vision Heartbeat 연결 장애
2. 카메라 오류
3. 추론 오류 또는 추론 갱신 중단
4. 브라우저에서 전달한 착석·부재 상태

### 10.2 상태별 기준

| 상태 | 판정 기준 | 색상 |
|---|---|---|
| present | 정상 연결 상태에서 브라우저 착석 상태 유지 | blue |
| away | 정상 연결 상태에서 연속 미탐지 10초 이상 | red |
| camera_error | 카메라 접근 또는 입력 장애 | gray |
| inference_error | 추론 오류, 마지막 추론 시각 누락 또는 15초 이상 추론 갱신 중단 | gray |
| disconnected | Screen 또는 Vision Heartbeat 누락 또는 30초 이상 수신 중단 | gray |

초기 Heartbeat가 아직 수신되지 않은 경우에도 `disconnected`로 판정한다.

### 10.3 주기적 상태 확인

백엔드에서는 5초 대기 주기로 활성 시험 세션의 상태를 확인하는 백그라운드 작업을 실행한다.

Heartbeat 또는 추론 갱신이 중단된 경우 클라이언트의 추가 요청 없이도 최신 수신값을 기반으로 유효 상태를 재계산한다.

유효 상태가 마지막 기록된 이벤트와 달라진 경우 상태 변경 이벤트를 저장한다.

`vision_status`에는 클라이언트의 최신 수신값을 유지하며, 서버에서 판정한 연결 장애 상태로 해당 수신값을 직접 덮어쓰지 않는다.

관리자 상태 조회 API 역시 조회 시점에 유효 상태를 재계산하여 반환한다.

주기적 이벤트 기록에는 작업 실행 시간 및 스케줄링에 따른 지연이 발생할 수 있다.

여러 백엔드 Worker가 동시에 상태 확인 작업을 실행하더라도 시험 세션 행 잠금 및 `SKIP LOCKED`를 사용하여 중복 처리를 방지한다.

## 11. 관리자 대시보드 연동

**연동 담당: 인프라 담당자**

### 11.1 조회 API

```http
GET /api/v1/admin/vision/status
```

관리자 로그인 세션을 사용하여 호출한다.

시작되었으며 종료 또는 만료되지 않은 시험 세션을 조회 대상으로 한다.

### 11.2 응답 구조

```json
{
  "items": [
    {
      "exam_session_id": "550e8400-e29b-41d4-a716-446655440000",
      "user_id": "550e8400-e29b-41d4-a716-446655440001",
      "display_name": "응시자",
      "course_id": "550e8400-e29b-41d4-a716-446655440002",
      "course_title": "AWS SAA",
      "started_at": "2026-12-21T04:50:00Z",
      "state": "present",
      "screen_received_at": "2026-12-21T05:00:00Z",
      "vision_received_at": "2026-12-21T05:00:00Z",
      "model_version": "yolo26n-fp32",
      "fps": 4.94,
      "last_inference_at": "2026-12-21T05:00:00Z",
      "sent_at": "2026-12-21T05:00:00Z",
      "confidence": 0.91,
      "color": "blue",
      "ready": true
    }
  ],
  "total": 1,
  "server_time": "2026-12-21T05:00:01Z"
}
```

예시의 식별자 및 시간은 설명을 위한 가상 데이터이다.

Vision 데이터가 아직 수신되지 않은 활성 시험도 조회 결과에 포함된다. 이 경우 일부 수신 시각, 모델 버전 및 성능 지표는 null일 수 있으며 유효 상태는 `disconnected`로 반환된다.

관리자 화면에서는 null 값을 정상적으로 처리해야 한다.

### 11.3 화면 표시 항목

| 항목 | 표시 기준 |
|---|---|
| 응시자 | display_name |
| 과정 | course_title |
| 시험 시작 시각 | started_at |
| 착석 상태 | state |
| 상태 색상 | color |
| 모델 버전 | model_version |
| 추론 FPS | fps |
| 시험 화면 연결 | screen_received_at |
| Vision 연결 | vision_received_at |
| 마지막 추론 | last_inference_at |

관리자 화면은 5초 간격으로 API를 조회하도록 연동한다.

상태 색상과 최종 판정은 서버 응답을 기준으로 표시하며 프론트엔드에서 별도의 착석 판정 알고리즘을 구현하지 않는다.

### 11.4 모델 성능 비교

실시간 착석 모니터링과 별도로 FP32·INT8 모델의 사전 측정 결과를 관리자 대시보드에 표시한다.

모델 성능 비교 데이터 및 화면 구성은 `VISION_BENCHMARK.md`에서 정의한다.

## 12. 데이터베이스 및 데이터 보존

### 12.1 관련 테이블

| 테이블 | 역할 |
|---|---|
| exam_sessions | 시험 세션 및 종료 상태 |
| vision_status | 활성 시험의 최신 모니터링 수신값 |
| vision_events | 착석 상태 변경 및 기술적 장애 이벤트 |
| vision_daily_stats | 일별 집계 통계 |

### 12.2 시험 종료 처리

`exam_sessions.ended_at`이 최초로 기록되면 데이터베이스의 `vision_close` 트리거가 실행된다.

해당 트리거는 `finish_vision()` 함수를 호출하여 다음 처리를 수행한다.

- 시험 세션별 Vision 이벤트 집계
- 한국 시간(Asia/Seoul) 기준 종료일 적용
- 과정·모델·상태별 일별 통계 저장
- 실시간 `vision_status` 삭제
- 착석·부재·종료 관련 이벤트 삭제
- 기술적 장애 이벤트의 보존 기한 설정

기술적 장애 이벤트는 시험 종료 후 168시간의 보존 기한을 적용한다.

일별 집계 통계는 개인 식별자 및 시험 세션 식별자를 포함하지 않으며, 90일 보존 기준을 적용한다.

시험 시간이 만료되는 것만으로 종료 처리 트리거가 실행되지는 않는다. 시험 만료 또는 종료 처리 과정에서 LMS가 `ended_at`을 기록해야 한다.

### 12.3 만료 데이터 정리

데이터베이스의 `purge_vision()` 함수는 다음 데이터를 삭제한다.

- 보존 기한이 만료된 Vision 이벤트
- 한국 시간 기준 90일 이상 경과한 일별 집계 통계

해당 정리 함수는 구현되어 있으나 만료 데이터의 실제 삭제는 함수 실행을 전제로 한다.

운영 환경에서 해당 함수의 주기적 실행 여부를 별도로 확인해야 한다.

Vision 상태 확인 백그라운드 작업과 만료 데이터 삭제 작업은 서로 다른 기능이다.

## 13. 배포 환경 요구사항

**연동 담당: 인프라 담당자**

### 13.1 HTTPS

브라우저 카메라 접근은 보안 컨텍스트에서 허용된다.

- 로컬 개발: localhost 또는 127.0.0.1
- 운영 환경: HTTPS

운영 환경에서는 기존 인증 쿠키 및 CSRF 정책을 유지한다.

### 13.2 Cross-Origin Isolation

ONNX Runtime Web의 WASM 멀티스레드 실행을 위해 다음 응답 헤더를 적용한다.

```http
Cross-Origin-Opener-Policy: same-origin
Cross-Origin-Embedder-Policy: require-corp
```

Vite 개발 및 미리보기 환경과 Nginx 설정에 해당 헤더를 반영하였다.

운영 환경에서는 로드밸런서 및 프록시를 통과한 최종 응답에서도 헤더가 유지되는지 확인한다.

### 13.3 모델 및 WASM 파일

다음 리소스가 브라우저에서 정상적으로 로딩되어야 한다.

- `/models/yolo26n.onnx`
- Vite에서 생성한 Web Worker 파일
- ONNX Runtime Web WASM 파일
- ONNX Runtime Web 런타임 모듈

외부 리소스를 추가하는 경우 Cross-Origin Isolation 정책과 충돌하지 않는지 확인한다.

### 13.4 WASM 스레드

Cross-Origin Isolation이 활성화된 경우 브라우저의 하드웨어 동시 실행 가능 수에 따라 최대 4개 WASM 스레드를 사용한다.

활성화되지 않은 경우 단일 스레드로 실행되며 추론 성능이 저하될 수 있다.

## 14. 통합 검증 체크리스트

### 14.1 LMS 연동

담당: 프론트엔드 담당자, 혜윤님

- [ ] 시험 시작 전 카메라 권한 요청
- [ ] YOLO 모델 정상 로딩
- [ ] ROI 설정 및 준비 상태 전달
- [ ] 준비 완료 후 시험 시작
- [ ] 실제 시험 UUID 연결
- [ ] Screen Heartbeat 정상 전송
- [ ] Vision Heartbeat 정상 전송
- [ ] 시험 진행 중 ROI 변경 제한
- [ ] 10초 연속 미탐지 후 자리 비움 판정
- [ ] 복귀 시 즉시 착석 판정
- [ ] 시험 제출 후 카메라 및 Worker 종료
- [ ] 시험 종료 시 ended_at 기록
- [ ] 시험 종료 후 Vision 상태 정리
- [ ] 시험 만료 처리 및 데이터 정리 확인

### 14.2 관리자 대시보드 연동

담당: 인프라 담당자, 혜윤님

- [ ] 관리자 인증 확인
- [ ] 활성 시험 응시자 목록 조회
- [ ] 5초 주기 상태 갱신
- [ ] 착석·부재·장애 상태별 색상 표시
- [ ] Screen 및 Vision 연결 상태 구분
- [ ] 모델 버전 및 FPS 표시
- [ ] 초기 미수신 데이터의 null 값 처리
- [ ] 종료 및 만료된 시험 세션 목록 제외
- [ ] FP32·INT8 성능 비교 결과 표시

### 14.3 AWS 운영 환경

담당: 인프라 담당자, 혜윤님

- [ ] HTTPS 카메라 접근
- [ ] 동일 출처 API 요청
- [ ] JWT 쿠키 및 CSRF 정상 동작
- [ ] Cross-Origin Isolation 활성화
- [ ] WASM 멀티스레드 실행
- [ ] 모델 및 Worker 리소스 로딩
- [ ] 로드밸런서 경유 API 통신
- [ ] PostgreSQL 상태 저장
- [ ] 데이터 보존 정책 확인
- [ ] purge_vision() 주기적 실행 여부 확인

위 체크리스트는 실제 팀 통합 및 운영 환경에서 검증할 항목이며, 독립 개발 환경의 테스트 완료 여부와 구분한다.

## 15. 기술적 한계

현재 기능은 ROI 내부 사람 존재 여부를 판단하는 좌석 모니터링 기능이다.

응시자 본인의 신원을 확인하거나 사진·영상 위장을 판별하지 않는다. 다른 사람이 ROI 내부에 위치하는 경우에도 착석으로 판정될 수 있다.

착석 상태는 관리자의 운영 참고 정보로 제공하며 부정행위 확정 또는 자동 감점의 근거로 사용하지 않는다.

## 16. 관련 문서

- [YOLO 모델 선정 및 성능 평가](../vision/README.md)
- [관리자 대시보드 모델 성능 비교 연동 명세](VISION_BENCHMARK.md)
