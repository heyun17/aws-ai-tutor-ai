import {PERIOD_MS,RETRY_MS,STALE_MS} from './core.js';

class Detector {
  constructor(){
    this.worker=new Worker(new URL('./detector.worker.js',import.meta.url),{type:'module'});
    this.seq=0;this.pending=null;this.closed=false;
    this.worker.onmessage=({data})=>{
      if(this.pending?.id!==data.id)return;
      const p=this.pending;this.pending=null;clearTimeout(p.timer);
      data.ok?p.resolve(data):p.reject(Error(data.error));
    };
    this.worker.onerror=e=>this.fail(Error(e.message||'Worker error'));
  }
  fail(error){
    if(this.pending){clearTimeout(this.pending.timer);this.pending.reject(error);this.pending=null;}
  }
  request(type,data={},transfer=[],timeout=STALE_MS){
    if(this.closed||this.pending)return Promise.reject(Error('Detector unavailable'));
    return new Promise((resolve,reject)=>{
      const id=++this.seq;
      this.pending={id,resolve,reject,timer:setTimeout(()=>{this.fail(Error('Inference worker timeout'));this.close();},timeout)};
      try{this.worker.postMessage({id,type,...data},transfer);}
      catch(e){this.fail(e);}
    });
  }
  close(){if(this.closed)return;this.closed=true;this.fail(Error('Detector stopped'));this.worker.terminate();}
}
function wait(ms){return new Promise(r=>setTimeout(r,ms));}

export class CameraPipeline {
  constructor(video,modelUrl,callbacks){
    this.video=video;this.modelUrl=modelUrl;this.cb=callbacks;
    this.closed=false;this.stream=null;this.detector=null;this.timer=null;
    this.lastMediaTime=-1;this.lastFrameAt=0;
  }
  start(){this.run();}
  cleanup(){
    this.stream?.getTracks().forEach(t=>t.stop());
    this.stream=null;this.video.srcObject=null;
    this.detector?.close();this.detector=null;
  }
  stop(){this.closed=true;clearTimeout(this.timer);this.cleanup();}
  async run(){
    while(!this.closed){
      let failureState='camera_error';
      try{
        this.cb.phase('loading');
        if(!navigator.mediaDevices?.getUserMedia)throw Error('HTTPS 또는 localhost에서 카메라에 접근해야 합니다.');
        failureState='inference_error';
        this.detector=new Detector();
        const model=this.detector.request('load',{url:this.modelUrl},[],60000);
        // Prevent a rejection during the camera-permission prompt from becoming unhandled.
        model.catch(()=>{});
        failureState='camera_error';
        const stream=await navigator.mediaDevices.getUserMedia({video:{width:{ideal:640},height:{ideal:480}},audio:false});
        if(this.closed){stream.getTracks().forEach(t=>t.stop());return;}
        this.stream=stream;this.video.srcObject=stream;
        await this.video.play();
        failureState='inference_error';
        const loaded=await model;
        if(this.closed)return;
        this.cb.loaded(loaded);
        this.lastMediaTime=-1;this.lastFrameAt=performance.now();
        this.cb.phase('running');
        while(!this.closed){
          failureState='camera_error';
          const start=performance.now();
          const track=stream.getVideoTracks()[0];
          if(!track||track.readyState!=='live')throw Error('카메라 연결이 끊어졌습니다.');
          if(this.video.readyState>=2&&this.video.videoWidth>0&&this.video.currentTime!==this.lastMediaTime&&!track.muted){
            this.lastMediaTime=this.video.currentTime;
            this.lastFrameAt=start;
            const bitmap=await createImageBitmap(this.video);
            if(this.closed){bitmap.close();return;}
            let output;
            failureState='inference_error';
            try{output=await this.detector.request('detect',{bitmap},[bitmap]);}
            catch(e){bitmap.close();throw e;}
            if(this.closed)return;
            const now=performance.now();
            this.cb.frame({...output,now,totalMs:now-start,width:this.video.videoWidth,height:this.video.videoHeight});
          }else if(start-this.lastFrameAt>=STALE_MS)throw Error('카메라 프레임 갱신이 중단됐습니다.');
          await wait(Math.max(0,PERIOD_MS-(performance.now()-start)));
        }
      }catch(e){
        if(this.closed)return;
        this.cleanup();this.cb.error(e,failureState);this.cb.phase('error');
        // A denied permission requires a user gesture/settings change, not repeated prompts.
        if(e.name==='NotAllowedError'||e.name==='SecurityError'||!navigator.mediaDevices?.getUserMedia)return;
        await wait(RETRY_MS);
      }
    }
  }
}
