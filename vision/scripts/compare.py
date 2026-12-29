import cv2, numpy as np, time, json, os, psutil
from pathlib import Path
from ultralytics import YOLO
import onnxruntime as ort

from paths import FP32, WORK, RESULTS
models = ['yolov8n','yolo11n','yolo26n']
root = RESULTS; root.mkdir(exist_ok=True)
paths = []
for name in models:
    p = FP32 if name == 'yolo26n' else WORK / (name+'.onnx')
    if not p.exists():
        exported = YOLO(str(WORK / (name+'.pt'))).export(format='onnx', imgsz=640, device='cpu', batch=1, dynamic=False, simplify=True, opset=17)
        if Path(exported).resolve() != p.resolve():
            Path(exported).replace(p)
    paths.append(p)
print('Capture two scenes: seated person, then empty seat. SPACE captures, ESC cancels.')
cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
if not cam.isOpened(): raise RuntimeError('Camera unavailable')
frames=[]
try:
    for label in ['PRESENT','ABSENT']:
        while True:
            ok, frame=cam.read()
            if not ok: raise RuntimeError('Camera read failed')
            preview=frame.copy(); cv2.putText(preview,label+' - SPACE to capture',(10,30),0,.7,(0,255,0),2)
            cv2.imshow('Local camera',preview)
            k=cv2.waitKey(1)&255
            if k==27: raise SystemExit('Cancelled')
            if k==32: frames.append(frame.copy()); break
finally:
    cam.release(); cv2.destroyAllWindows()

def tensor(frame):
    h,w=frame.shape[:2]; r=min(640/h,640/w); a=cv2.resize(frame,(round(w*r),round(h*r)))
    canvas=np.full((640,640,3),114,np.uint8); y=(640-a.shape[0])//2; x=(640-a.shape[1])//2
    canvas[y:y+a.shape[0],x:x+a.shape[1]]=a
    return np.ascontiguousarray(canvas[:,:,::-1].transpose(2,0,1)[None],dtype=np.float32)/255

inputs=list(map(tensor,frames)); results=[]
for name,p in zip(models,paths):
    opts=ort.SessionOptions(); opts.intra_op_num_threads=4; opts.inter_op_num_threads=1
    session=ort.InferenceSession(str(p),sess_options=opts,providers=['CPUExecutionProvider']); key=session.get_inputs()[0].name
    def infer(x): return session.run(None,{key:x})
    for i in range(20): infer(inputs[i%2])
    times=[]
    for i in range(100):
        start=time.perf_counter(); infer(inputs[i%2]); times.append((time.perf_counter()-start)*1000)
    del session
    detector=YOLO(str(p),task='detect')
    counts=[]
    for frame in frames:
        pred=detector.predict(frame,imgsz=640,conf=.25,classes=[0],device='cpu',verbose=False)[0]
        counts.append(len(pred.boxes))
    row=dict(model=name,onnx_mb=round(p.stat().st_size/1e6,2),mean_ms=round(float(np.mean(times)),2),p95_ms=round(float(np.percentile(times,95)),2),inference_fps=round(1000/np.mean(times),2),process_rss_mb=round(psutil.Process().memory_info().rss/1e6,2),present_count=counts[0],absent_count=counts[1],scene_checks_pass=counts[0]>0 and counts[1]==0)
    results.append(row); print(json.dumps(row)); del detector
    (root/'comparison.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
print('Saved results/comparison.json. Camera images were not saved.')
