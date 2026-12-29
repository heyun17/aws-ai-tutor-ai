import {HEARTBEAT_MS, RETRY_MS} from './core.js';

// One in-flight HTTP call, no unbounded queue. Retry latest status after a failure.
export class Reporter {
  constructor(examSessionId, send, onConnection=()=>{}) {
    this.id=examSessionId; this.send=send; this.onConnection=onConnection;
    this.lastState=null; this.lastHeartbeat=-Infinity; this.retryAt=0;
    this.closed=false;this.busy=false;this.pending=null;this.controller=null;
  }
  tick(snapshot, now=performance.now()) {
    if(this.closed)return Promise.resolve();
    this.pending={snapshot,now};
    if(this.busy||now<this.retryAt)return Promise.resolve();
    return this.flush();
  }
  async flush() {
    if(this.closed||this.busy||!this.pending)return;
    const {snapshot,now}=this.pending;this.pending=null;
    if(now<this.retryAt)return;
    const change=snapshot.state!==this.lastState;
    const heartbeat=now-this.lastHeartbeat>=HEARTBEAT_MS;
    if(!change&&!heartbeat)return;
    const payload={exam_session_id:this.id,state:snapshot.state,model_version:snapshot.model_version,
      fps:Number(snapshot.fps.toFixed(2)),last_inference_at:snapshot.last_inference_at,sent_at:new Date().toISOString()};
    if(Number.isFinite(snapshot.confidence))payload.confidence=snapshot.confidence;
    this.busy=true;this.controller=new AbortController();
    try{
      if(change){await this.send('events',payload,this.controller.signal);this.lastState=snapshot.state;}
      if(!this.closed&&heartbeat){await this.send('heartbeat',{...payload,sent_at:new Date().toISOString()},this.controller.signal);this.lastHeartbeat=now;}
      if(!this.closed)this.onConnection('connected');
    }catch(e){
      if(!this.closed){this.retryAt=Math.max(now,this.pending?.now??now)+RETRY_MS;this.onConnection('retrying',e);}
    }finally{
      this.busy=false;this.controller=null;
      if(!this.closed&&this.pending&&this.pending.now>=this.retryAt)await this.flush();
    }
  }
  close(){this.closed=true;this.pending=null;this.controller?.abort();}
}

export function createVisionTransport(getCsrfToken, fetchImpl=globalThis.fetch) {
  return async (kind,payload,signal)=>{
    const csrf=getCsrfToken();
    if(!csrf)throw Error('CSRF token missing');
    if(kind!=='events'&&kind!=='heartbeat')throw Error('Invalid vision endpoint');
    const timeout=AbortSignal.timeout(5000);
    const response=await fetchImpl('/api/v1/vision/'+kind,{
      method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},
      body:JSON.stringify(payload),signal:signal?AbortSignal.any([signal,timeout]):timeout
    });
    if(!response.ok)throw Error('Vision API HTTP '+response.status);
  };
}
