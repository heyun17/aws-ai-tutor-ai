from pathlib import Path

VISION = Path(__file__).resolve().parents[1]
REPO = VISION.parent
FP32 = REPO / "frontend" / "public" / "models" / "yolo26n.onnx"
INT8 = VISION / "models" / "yolo26n_int8.onnx"
WORK = VISION / "reproduced"
RESULTS = WORK / "results"

WORK.mkdir(parents=True, exist_ok=True)
RESULTS.mkdir(parents=True, exist_ok=True)
