import argparse, json, os, platform, subprocess, sys, time
from pathlib import Path

from paths import FP32, INT8, RESULTS

def worker(model, hz, seconds, profile=False):
    import numpy as np
    import onnxruntime as ort
    import psutil
    p=psutil.Process()
    opts=ort.SessionOptions(); opts.intra_op_num_threads=4; opts.inter_op_num_threads=1
    opts.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    opts.add_session_config_entry('session.intra_op.allow_spinning','0')
    opts.add_session_config_entry('session.inter_op.allow_spinning','0')
    opts.enable_profiling=profile
    if profile: opts.profile_file_prefix=str(RESULTS/('profile_'+model.stem))
    baseline=p.memory_info().rss
    s=ort.InferenceSession(str(model),opts,providers=['CPUExecutionProvider'])
    x=np.random.default_rng(42).random((1,3,640,640),dtype=np.float32)
    feed={s.get_inputs()[0].name:x}
    for _ in range(20): s.run(None,feed)
    peak=p.memory_info().rss; start=time.perf_counter(); cpu=p.cpu_times(); lat=[]; missed=0
    for i in range(hz*seconds):
        deadline=start+i/hz
        time.sleep(max(0,deadline-time.perf_counter()))
        t=time.perf_counter(); s.run(None,feed); end=time.perf_counter()
        lat.append((end-t)*1000); missed+=end>deadline+1/hz
        peak=max(peak,p.memory_info().rss)
    time.sleep(max(0,start+seconds-time.perf_counter()))
    elapsed=time.perf_counter()-start; after=p.cpu_times(); cores=((after.user+after.system)-(cpu.user+cpu.system))/elapsed
    result=dict(model=model.name,hz=hz,frames=len(lat),elapsed_s=elapsed,mean_ms=float(np.mean(lat)),p95_ms=float(np.percentile(lat,95)),deadline_misses=missed,cpu_core_percent=cores*100,cpu_machine_percent=cores*100/psutil.cpu_count(),rss_baseline_mb=baseline/1e6,rss_sampled_peak_mb=peak/1e6,rss_increment_mb=(peak-baseline)/1e6)
    if profile:
        path=s.end_profiling(); events=json.loads(Path(path).read_text()); ops={}
        for e in events:
            if e.get('cat')=='Node' and e.get('name','').endswith('kernel_time'):
                op=e.get('args',{}).get('op_name','unknown'); ops[op]=ops.get(op,0)+e.get('dur',0)
        result['profile_operator_total_us']=dict(sorted(ops.items(),key=lambda kv:-kv[1])); result['profile_path']=path
    print(json.dumps(result))

def main():
    a=argparse.ArgumentParser(); a.add_argument('--worker'); a.add_argument('--hz',type=int,default=5); a.add_argument('--seconds',type=int,default=20); a.add_argument('--profile',action='store_true'); args=a.parse_args()
    if args.worker: return worker(Path(args.worker),args.hz,args.seconds,args.profile)
    import onnxruntime as ort, psutil
    models=[FP32,INT8]; out=RESULTS; out.mkdir(exist_ok=True)
    if not all(p.is_file() for p in models): raise SystemExit('Missing FP32 or INT8 model')
    cpu=platform.processor()
    if os.name=='nt':
        try: cpu=subprocess.check_output(['powershell','-NoProfile','-Command','(Get-CimInstance Win32_Processor).Name'],text=True).strip()
        except Exception: pass
    result={'cpu':cpu,'logical_cpus':psutil.cpu_count(),'physical_cpus':psutil.cpu_count(logical=False),'ort':ort.__version__,'threads':4,'spinning':False,'input':'fixed synthetic tensor; no camera','measurements':[],'profiles':[]}
    for hz in (5,10):
        for order in (models,models[::-1]):
            for model in order:
                print(f'Testing {model.name} at {hz} Hz...',flush=True)
                cmd=[sys.executable,__file__,'--worker',str(model),'--hz',str(hz),'--seconds','15']
                row=json.loads(subprocess.check_output(cmd,text=True)); result['measurements'].append(row); print(json.dumps(row),flush=True)
    for model in models:
        row=json.loads(subprocess.check_output([sys.executable,__file__,'--worker',str(model),'--hz','5','--seconds','3','--profile'],text=True)); result['profiles'].append(row)
    (out/'fixed_rate_comparison.json').write_text(json.dumps(result,indent=2)); print('Saved results/fixed_rate_comparison.json')
if __name__=='__main__': main()
