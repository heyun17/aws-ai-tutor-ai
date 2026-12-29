import test from 'node:test';
import assert from 'node:assert/strict';
import {letterbox,decode,rgbaToCHW,inROI,roiFromPoints,roiFromPerson,SeatState,Metrics} from '../../src/learner/vision/core.js';
import {Reporter,createVisionTransport} from '../../src/learner/vision/reporter.js';

test('letterbox and RGB CHW normalization',()=>{
  const g=letterbox(640,480);assert.deepEqual([g.nw,g.nh,g.x,g.y],[640,480,0,80]);
  const rgba=new Uint8Array(640*640*4);rgba.set([255,128,64,255]);
  const chw=rgbaToCHW(rgba);assert.equal(chw[0],1);assert.ok(Math.abs(chw[640*640]-128/255)<1e-7);assert.ok(Math.abs(chw[2*640*640]-64/255)<1e-7);
});
test('end-to-end output, class filter and inverse letterbox',()=>{
  const b=decode(new Float32Array([100,180,300,380,.8,0,100,180,300,380,.9,1,100,180,300,380,.2,0]),[1,3,6],letterbox(640,480));
  assert.equal(b.length,1);assert.deepEqual([b[0].x1,b[0].y1,b[0].x2,b[0].y2],[100/640,100/480,300/640,300/480]);
});
test('84-channel output with class filter and NMS',()=>{
  const n=4,data=new Float32Array(84*n);
  for(let i=0;i<n;i++){data[i]=i===3?500:200;data[n+i]=200;data[2*n+i]=100;data[3*n+i]=100;data[4*n+i]=[.8,.7,.9,.1][i];}
  data[5*n+2]=.95;
  const b=decode(data,[1,84,n],letterbox(640,640));
  assert.equal(b.length,1);assert.ok(Math.abs(b[0].score-.8)<1e-6);
});
test('ROI normalized, reverse drag and boundary',()=>{
  const roi=roiFromPoints({x:.8,y:.8},{x:.2,y:.2});
  assert.ok(inROI({x1:.1,x2:.3,y1:.1,y2:.3},roi));assert.equal(inROI({x1:.01,x2:.1,y1:.01,y2:.1},roi),false);assert.equal(roiFromPoints({x:.1,y:.1},{x:.11,y:.11}),null);
});
test('single person calibration pads and clamps a fixed seat area',()=>{
  const box={x1:.2,y1:.1,x2:.8,y2:.9,score:.9};
  const roi=roiFromPerson([box]);
  assert.ok(Math.abs(roi.x-.08)<1e-9);assert.equal(roi.y,0);
  assert.ok(Math.abs(roi.w-.84)<1e-9);assert.equal(roi.h,1);
  assert.ok(inROI(box,roi));
  assert.equal(inROI({x1:.01,x2:.04,y1:.1,y2:.2},roi),false);
  assert.equal(roiFromPerson([]),null);assert.equal(roiFromPerson([box,box]),null);
  assert.equal(roiFromPerson([{...box,x1:NaN}]),null);
  assert.equal(roiFromPerson([{...box,x2:box.x1}]),null);
});
test('short absence remains present, 10 seconds away, return',()=>{
  const s=new SeatState();assert.equal(s.update(true,0),'present');
  for(let t=200;t<10200;t+=200)assert.equal(s.update(false,t),'present');
  assert.equal(s.update(false,10200),'away');assert.equal(s.update(true,10400),'present');
});
test('camera interruption invalidates absence interval',()=>{
  const s=new SeatState();s.update(true,0);s.update(false,200);assert.equal(s.update(false,12000),'camera_error');
  assert.equal(s.update(null,12200),'camera_error');assert.equal(s.update(true,12400),'present');
});
test('metrics are rolling and count deadline misses',()=>{
  const m=new Metrics();m.add(0,30);m.add(200,250);let r=m.snapshot();assert.equal(r.fps,5);assert.equal(r.deadline_misses,1);assert.equal(r.p95_ms,250);
});
const snap=state=>({state,model_version:'yolo26n-fp32',fps:5,last_inference_at:'2026-12-21T00:00:00Z',confidence:null});
test('reporter immediate change, independent 10-second heartbeat, stop',async()=>{
  const rows=[];const r=new Reporter('exam',async(k,p)=>rows.push([k,p.state]));
  await r.tick(snap('present'),0);await r.tick(snap('present'),9000);await r.tick(snap('away'),9500);await r.tick(snap('away'),10000);
  assert.deepEqual(rows,[['events','present'],['heartbeat','present'],['events','away'],['heartbeat','away']]);
  r.close();await r.tick(snap('present'),20000);assert.equal(rows.length,4);
});
test('reporter retries latest state and avoids retry before two seconds',async()=>{
  const rows=[];let failure=true;const r=new Reporter('exam',async(k,p)=>{if(failure)throw Error('offline');rows.push([k,p.state]);});
  await r.tick(snap('present'),0);failure=false;await r.tick(snap('away'),1000);assert.equal(rows.length,0);await r.tick(snap('away'),2000);
  assert.deepEqual(rows,[['events','away'],['heartbeat','away']]);
});
test('HTTP adapter: same-origin cookie, CSRF, exact whitelist payload',async()=>{
  let req;const t=createVisionTransport(()=> 'secret',(url,options)=>{req={url,options};return {ok:true};});
  const payload={exam_session_id:'exam',...snap('present')};await t('events',payload);
  assert.equal(req.url,'/api/v1/vision/events');assert.equal(req.options.credentials,'same-origin');assert.equal(req.options.headers['X-CSRF-Token'],'secret');assert.deepEqual(JSON.parse(req.options.body),payload);
});

