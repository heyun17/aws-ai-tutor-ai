import gc, json, time, platform
from pathlib import Path
import cv2
import numpy as np
import onnx
import onnxruntime as ort
import psutil
from onnxruntime.quantization import CalibrationDataReader, QuantFormat, QuantType, CalibrationMethod, quantize_static
from onnxruntime.quantization.shape_inference import quant_pre_process

from paths import FP32, WORK, RESULTS
FP = FP32
INT = WORK / 'yolo26n_int8.onnx'
PRE = WORK / 'yolo26n_preprocessed.onnx'
OUT = RESULTS
CONF = .25
WINDOW = 'Local calibration and evaluation - ESC cancels'

def tensor(frame):
    h,w = frame.shape[:2]; r = min(640/h,640/w)
    a = cv2.resize(frame,(round(w*r),round(h*r)))
    canvas = np.full((640,640,3),114,np.uint8)
    y=(640-a.shape[0])//2; x=(640-a.shape[1])//2
    canvas[y:y+a.shape[0],x:x+a.shape[1]]=a
    return np.ascontiguousarray(canvas[:,:,::-1].transpose(2,0,1)[None],dtype=np.float32)/255, r,x,y

def decode(rows):
    if rows.ndim != 3 or rows.shape[0] != 1:
        raise RuntimeError(f'Unsupported output: {rows.shape}')
    if rows.shape[-1] == 6:
        return rows[0]
    if rows.shape[1] == 84:
        raw = rows[0].T
        scores = raw[:,4:]
        classes = scores.argmax(axis=1)
        confidence = scores.max(axis=1)
        keep = (classes == 0) & (confidence >= CONF)
        xywh = raw[keep,:4]
        conf = confidence[keep]
        if not len(xywh): return np.empty((0,6),np.float32)
        boxes = xywh.copy()
        boxes[:,:2] -= boxes[:,2:]/2
        ids = cv2.dnn.NMSBoxes(boxes.tolist(),conf.tolist(),CONF,.7)
        ids = np.asarray(ids,dtype=int).reshape(-1)
        boxes[:,2:] += boxes[:,:2]
        return np.column_stack((boxes[ids],conf[ids],np.zeros(len(ids))))
    raise RuntimeError(f'Unsupported output: {rows.shape}')

def present(output, frame, roi):
    rows=np.asarray(output)
    rows = decode(rows)
    h,w=frame.shape[:2]; r=min(640/h,640/w)
    px=(640-round(w*r))//2; py=(640-round(h*r))//2
    x,y,rw,rh=roi
    for a,b,c,d,score,cls in rows:
        if score < CONF or int(cls)!=0: continue
        a,c=np.clip((np.array([a,c])-px)/r,0,w)
        b,d=np.clip((np.array([b,d])-py)/r,0,h)
        if x <= (a+c)/2 <= x+rw and y <= (b+d)/2 <= y+rh: return True
    return False

class Reader(CalibrationDataReader):
    def __init__(self, frames, key): self.frames=frames; self.key=key; self.rewind()
    def rewind(self): self.it=iter(self.frames)
    def get_next(self):
        f=next(self.it,None)
        return None if f is None else {self.key:tensor(f)[0]}

def capture():
    cam=cv2.VideoCapture(0,cv2.CAP_DSHOW)
    if not cam.isOpened(): raise RuntimeError('Camera unavailable')
    cal=[]; ev=[]
    def read():
        ok,f=cam.read()
        if not ok: raise RuntimeError('Camera read failed')
        return f
    try:
        input('Sit normally. Press ENTER to select seat ROI: ')
        roi=tuple(map(int,cv2.selectROI(WINDOW,read(),False,False)))
        if not roi[2] or not roi[3]: raise RuntimeError('ROI cancelled')
        for split,n in [('CAL',25),('EVAL',50)]:
            for scene in (1,2):
                for label in (True,False):
                    title=f'{split} scene {scene}: '+('PRESENT' if label else 'EMPTY')
                    print(title+' - prepare, then SPACE. Change lighting/background for scene 2 if possible.',flush=True)
                    start=time.monotonic(); armed=False; count=0; next_frame=0
                    while count<n:
                        f=read(); now=time.monotonic(); view=f.copy()
                        x,y,w,h=roi; cv2.rectangle(view,(x,y),(x+w,y+h),(255,180,0),2)
                        cv2.putText(view,f'{title} {count}/{n} '+('CAPTURING' if armed else 'SPACE'),(10,30),0,.6,(0,255,0),2)
                        cv2.imshow(WINDOW,view); k=cv2.waitKey(20)&255
                        if k==27: raise RuntimeError('Capture cancelled')
                        if not armed and k==32 and now-start>1.5:
                            armed=True; next_frame=now+2
                        if armed and now>=next_frame:
                            if split=='CAL': cal.append(f.copy())
                            else: ev.append((f.copy(),label,scene))
                            count+=1; next_frame=now+.25
                    print(f'Captured {n} frames in RAM',flush=True)
        return roi,cal,ev
    finally: cam.release(); cv2.destroyAllWindows()

def session(path):
    opts=ort.SessionOptions(); opts.intra_op_num_threads=4; opts.inter_op_num_threads=1
    return ort.InferenceSession(str(path),sess_options=opts,providers=['CPUExecutionProvider'])

def evaluate(path,ev,roi):
    gc.collect(); proc=psutil.Process(); baseline=proc.memory_info().rss
    s=session(path); key=s.get_inputs()[0].name
    for i in range(20): s.run(None,{key:tensor(ev[i][0])[0]})
    times=[]; total=[]; predictions=[]; peak=proc.memory_info().rss
    for frame,label,scene in ev:
        start=time.perf_counter(); inp=tensor(frame)[0]; t=time.perf_counter()
        output=s.run(None,{key:inp})[0]; end=time.perf_counter()
        pred=present(output,frame,roi); total.append((time.perf_counter()-start)*1000)
        times.append((end-t)*1000); predictions.append(pred); peak=max(peak,proc.memory_info().rss)
    labels=[e[1] for e in ev]
    tp=sum(p and l for p,l in zip(predictions,labels)); fp=sum(p and not l for p,l in zip(predictions,labels)); fn=sum(not p and l for p,l in zip(predictions,labels)); tn=len(labels)-tp-fp-fn
    row=dict(model=path.name,onnx_mb=path.stat().st_size/1e6,mean_ms=float(np.mean(times)),p95_ms=float(np.percentile(times,95)),inference_fps=1000/np.mean(times),pipeline_fps=1000/np.mean(total),process_rss_peak_mb=peak/1e6,rss_baseline_mb=baseline/1e6,tp=tp,fp=fp,fn=fn,tn=tn,precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None,accuracy=(tp+tn)/len(labels))
    print(json.dumps(row),flush=True); del s; gc.collect()
    return row,predictions

def main():
    if not FP.exists(): raise FileNotFoundError(FP)
    s=session(FP); key=s.get_inputs()[0].name
    shape=s.run(None,{key:np.zeros((1,3,640,640),np.float32)})[0].shape
    if len(shape)!=3 or shape[0]!=1 or (shape[-1]!=6 and shape[1]!=84): raise RuntimeError(f'Unsupported output: {shape}')
    print(f'Output shape: {shape}',flush=True)
    del s
    roi,cal,ev=capture()
    print('Quantizing 100 calibration frames (Conv, QDQ, signed INT8)...',flush=True)
    try:
        quant_pre_process(str(FP),str(PRE))
        quantize_static(str(PRE),str(INT),Reader(cal,key),quant_format=QuantFormat.QDQ,activation_type=QuantType.QInt8,weight_type=QuantType.QInt8,per_channel=True,calibrate_method=CalibrationMethod.MinMax,op_types_to_quantize=['Conv'])
    finally:
        PRE.unlink(missing_ok=True); cal.clear(); gc.collect()
    m=onnx.load(str(INT)); q=sum(n.op_type=='QuantizeLinear' for n in m.graph.node); dq=sum(n.op_type=='DequantizeLinear' for n in m.graph.node)
    if not q or not dq: raise RuntimeError('No QDQ nodes found')
    del m
    a,ap=evaluate(FP,ev,roi); b,bp=evaluate(INT,ev,roi)
    OUT.mkdir(exist_ok=True)
    report=dict(cpu=platform.processor(),ort=ort.__version__,threads=4,confidence=CONF,roi=roi,calibration_frames=100,evaluation_frames=200,scene_note='Separate capture sessions; lighting variation operator-dependent; correlated video frames',quantization='Conv QDQ QInt8/QInt8 per-channel MinMax',qdq_nodes=[q,dq],models=[a,b],agreement=sum(x==y for x,y in zip(ap,bp))/len(ap),frames=[dict(label=l,scene=sc,fp32=p,int8=i) for (_,l,sc),p,i in zip(ev,ap,bp)])
    (OUT/'quant_comparison.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('Saved model and numeric results only. No camera images saved.')

if __name__=='__main__': main()
