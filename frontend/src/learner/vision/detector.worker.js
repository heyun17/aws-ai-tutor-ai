import * as ort from 'onnxruntime-web/wasm';
import wasmUrl from 'onnxruntime-web/ort-wasm-simd-threaded.wasm?url';
import mjsUrl from 'onnxruntime-web/ort-wasm-simd-threaded.mjs?url';
import {SIZE,letterbox,rgbaToCHW,decode} from './core.js';

let session=null, canvas=null, ctx=null;
self.onmessage=async ({data:msg})=>{
  const {id,type}=msg;
  let input, result;
  try {
    if(type==='load'){
      ort.env.wasm.numThreads=self.crossOriginIsolated?Math.min(4,self.navigator.hardwareConcurrency||1):1;
      ort.env.wasm.proxy=false;
      ort.env.wasm.wasmPaths={wasm:new URL(wasmUrl,self.location.href).href,mjs:new URL(mjsUrl,self.location.href).href};
      session=await ort.InferenceSession.create(msg.url,{executionProviders:['wasm'],graphOptimizationLevel:'all'});
      if(session.inputNames.length!==1||session.outputNames.length!==1)throw Error('Unexpected model input/output count');
      canvas=new OffscreenCanvas(SIZE,SIZE);
      ctx=canvas.getContext('2d',{willReadFrequently:true,alpha:false});
      input=new ort.Tensor('float32',new Float32Array(3*SIZE*SIZE),[1,3,SIZE,SIZE]);
      result=await session.run({[session.inputNames[0]]:input});
      const out=result[session.outputNames[0]];
      decode(out.data,out.dims,letterbox(SIZE,SIZE)); // warm-up and validate model contract
      self.postMessage({id,ok:true,shape:[...out.dims],threads:ort.env.wasm.numThreads});
    }else if(type==='detect'){
      if(!session)throw Error('Model is not loaded');
      const bitmap=msg.bitmap, geo=letterbox(bitmap.width,bitmap.height);
      try{
        ctx.fillStyle='rgb(114,114,114)';ctx.fillRect(0,0,SIZE,SIZE);
        ctx.drawImage(bitmap,geo.x,geo.y,geo.nw,geo.nh);
      }finally{bitmap.close();}
      input=new ort.Tensor('float32',rgbaToCHW(ctx.getImageData(0,0,SIZE,SIZE).data),[1,3,SIZE,SIZE]);
      const started=performance.now();
      result=await session.run({[session.inputNames[0]]:input});
      const inferenceMs=performance.now()-started;
      const out=result[session.outputNames[0]];
      self.postMessage({id,ok:true,boxes:decode(out.data,out.dims,geo),inferenceMs});
    } else throw Error('Unknown worker command');
  }catch(error){
    msg.bitmap?.close();
    self.postMessage({id,ok:false,error:String(error?.message||error)});
  }finally{
    input?.dispose();
    if(result)for(const tensor of Object.values(result))tensor.dispose();
  }
};
