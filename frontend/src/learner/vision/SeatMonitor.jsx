import React,{useEffect,useRef,useState} from 'react';
import {CameraPipeline} from './camera.js';
import {SeatState,Metrics,inROI,roiFromPerson,STALE_MS} from './core.js';
import {Reporter,createVisionTransport} from './reporter.js';
import './vision.css';

export const MODELS={
  fp32:{url:'/models/yolo26n.onnx',version:'yolo26n-fp32'},
};
const empty=version=>({state:'camera_error',model_version:version,fps:0,last_inference_at:null,confidence:null,missingSince:null,hit:false,boxes:[],frames:0,mean_ms:0,p95_ms:0,deadline_misses:0,inferenceMs:0,width:640,height:480});
const boxStyle=(x,y,w,h)=>({left:x*100+'%',top:y*100+'%',width:w*100+'%',height:h*100+'%'});

/**
 * enabled: start preflight; keep true while the exam runs. Set false on submit/unmount.
 * examSessionId: null during preflight; pass server exam_id only after ready=true.
 * csrfToken: use existing /auth/me response. Supply transport only for controlled testing.
 */
export function SeatMonitor({enabled,examSessionId=null,csrfToken,model=MODELS.fp32,transport,onReadyChange,onStatusChange,onConnectionChange}){
  const video=useRef(null),roiRef=useRef(null),seat=useRef(new SeatState()),metrics=useRef(new Metrics());
  const snap=useRef(empty(model.version)),lastFrame=useRef(null),cb=useRef({}),csrf=useRef(csrfToken);
  const reporter=useRef(null);
  const [roi,setROI]=useState(null),[display,setDisplay]=useState(snap.current);
  const [phase,setPhase]=useState('idle'),[error,setError]=useState(''),[loaded,setLoaded]=useState(null),[retry,setRetry]=useState(0);
  const [connection,setConnection]=useState('idle');
  const [ready,setReady]=useState(false);
  cb.current={onReadyChange,onStatusChange,onConnectionChange};csrf.current=csrfToken;
  const reportReady=value=>{setReady(value);};
  useEffect(()=>{cb.current.onReadyChange?.(ready);},[ready]);
  useEffect(()=>{cb.current.onStatusChange?.(display);},[display]);
  useEffect(()=>{cb.current.onConnectionChange?.(connection);},[connection]);
  useEffect(()=>{
    setLoaded(null);setError('');setPhase(enabled?'loading':'idle');
    reportReady(false);
    if(!enabled){roiRef.current=null;setROI(null);setDisplay(empty(model.version));snap.current=empty(model.version);return;}
    seat.current=new SeatState();metrics.current=new Metrics();snap.current=empty(model.version);lastFrame.current=null;setDisplay(snap.current);
    function fail(e,state='camera_error'){
      seat.current.update(null,performance.now());lastFrame.current=null;
      snap.current={...snap.current,state,missingSince:null,hit:false,fps:0,confidence:null,boxes:[]};
      reportReady(false);setLoaded(null);setError(e?.message||String(e));setDisplay(snap.current);
      reporter.current?.tick(snap.current);
    }
    const pipeline=new CameraPipeline(video.current,new URL(model.url,window.location.href).href,{
      phase:setPhase,loaded:x=>{setLoaded(x);setError('');},
      error:fail,
      frame:frame=>{
        const area=roiRef.current;
        const hits=frame.boxes.filter(b=>inROI(b,area));
        const hit=hits.length>0;
        lastFrame.current=frame.now;
        metrics.current.add(frame.now,frame.totalMs);
        const state=area?seat.current.update(hit,frame.now):seat.current.update(null,frame.now);
        const stats=metrics.current.snapshot();
        snap.current={...stats,state,model_version:model.version,last_inference_at:new Date().toISOString(),confidence:hit?Math.max(...hits.map(b=>b.score)):null,
          missingSince:seat.current.missingSince,hit,boxes:frame.boxes,width:frame.width,height:frame.height,inferenceMs:frame.inferenceMs};
        setDisplay(snap.current);reportReady(Boolean(area&&hit&&frame.boxes.length===1));reporter.current?.tick(snap.current,frame.now);
      }
    });
    pipeline.start();
    const timer=setInterval(()=>{
      if(lastFrame.current!==null&&performance.now()-lastFrame.current>=STALE_MS)fail(Error('추론 갱신이 15초 이상 중단됐습니다.'),'inference_error');
      reporter.current?.tick(snap.current);
    },200);
    const unload=()=>pipeline.stop();
    window.addEventListener('pagehide',unload);
    return ()=>{clearInterval(timer);window.removeEventListener('pagehide',unload);pipeline.stop();};
  },[enabled,model.url,model.version,retry]);
  useEffect(()=>{
    if(!enabled||!examSessionId){setConnection('idle');return;}
    setConnection('connecting');
    const r=new Reporter(examSessionId,transport||createVisionTransport(()=>csrf.current),(status)=>setConnection(status));
    reporter.current=r;
    r.tick(snap.current);
    return ()=>{r.close();if(reporter.current===r)reporter.current=null;};
  },[enabled,examSessionId,transport]);
  function confirmSeat(){
    if(!enabled||examSessionId||!loaded||phase!=='running')return;
    // Use only a fresh, unambiguous detection; never expand or move the ROI during an exam.
    if(lastFrame.current===null||performance.now()-lastFrame.current>1000)return;
    const area=roiFromPerson(snap.current.boxes);
    if(!area)return;
    roiRef.current=area;setROI(area);seat.current=new SeatState();reportReady(false);
  }
  const canConfirm=enabled&&!examSessionId&&loaded&&phase==='running'&&display.boxes.length===1;
  const cameraProblem=Boolean(error||phase==='error'||display.state==='inference_error'||(examSessionId&&display.state==='camera_error'));
  // Warn locally only for a confirmed absence during an active exam, never during setup or a camera fault.
  const away=Boolean(enabled&&examSessionId&&loaded&&phase==='running'&&!cameraProblem&&display.state==='away');
  const status=!enabled?'대기':cameraProblem?'카메라 확인 필요':!loaded?'준비 중':examSessionId?(away?'자리 비움':connection==='retrying'?'연결 확인 중':'카메라 작동 중'):ready?'준비 완료':roi?'착석 위치 확인 중':'착석 위치 설정 필요';
  return <section className="vision-monitor">
    <div className="vision-header"><strong>카메라</strong><span role="status" className={'vision-pill '+(cameraProblem?'warn':away?'away':ready&&!examSessionId?'ok':'neutral')}>{status}</span></div>
    <div className={'vision-preview'+(away?' vision-preview-away':'')} style={{aspectRatio:display.width+'/'+display.height}}>
      <video ref={video} autoPlay playsInline muted aria-label="카메라 미리보기"/>
      {(!enabled||phase!=='running')&&<div className="vision-placeholder">{!enabled?'카메라 시작 전':phase==='error'?'카메라를 확인해 주세요.':'카메라를 확인하고 있습니다.'}</div>}
      {!examSessionId&&phase==='running'&&roi&&<div className="vision-overlay"><div className="vision-roi" style={boxStyle(roi.x,roi.y,roi.w,roi.h)}/></div>}
    </div>
    {away&&<div className="vision-away-warning" role="alert"><strong>착석 상태를 확인해 주세요.</strong><p>자리 비움이 감지되었습니다. 자리로 돌아와 주세요.</p></div>}
    {error&&<div className="vision-error" role="alert">카메라 권한 또는 연결 상태를 확인해 주세요. <button type="button" onClick={()=>setRetry(x=>x+1)}>다시 연결</button></div>}
    {!examSessionId&&loaded&&<div className="vision-help">
      {display.boxes.length>1?'카메라에 한 명만 보이도록 해 주세요.':display.boxes.length===0?'평소 시험을 보는 자세로 앉아 주세요.':ready?'착석 위치 설정이 완료되었습니다.':'평소 시험을 보는 자세에서 착석 위치를 확인해 주세요.'}
      <div><button type="button" disabled={!canConfirm} onClick={confirmSeat}>{roi?'착석 위치 다시 설정':'현재 착석 위치 설정'}</button></div>
    </div>}
    {examSessionId&&connection==='retrying'&&<p className="vision-help" role="status">연결을 복구하고 있습니다.</p>}
    <small className="vision-help">영상은 브라우저에서만 처리되며 저장하거나 전송하지 않습니다. 착석 상태는 자동 감점에 사용하지 않습니다.</small>
  </section>;
}
