export const PERIOD_MS = 200;
export const ABSENCE_MS = 10000;
export const HEARTBEAT_MS = 10000;
export const RETRY_MS = 2000;
export const STALE_MS = 15000;
export const SIZE = 640;
export const CONF = .25;
export const NMS_IOU = .45; // Same as seat_client.py
const clamp = (n, min, max) => Math.max(min, Math.min(max, n));

export function letterbox(width, height) {
  if (!(width > 0 && height > 0)) throw Error('Invalid frame dimensions');
  const scale = Math.min(SIZE / width, SIZE / height);
  const nw = Math.round(width * scale), nh = Math.round(height * scale);
  return {width, height, scale, nw, nh, x: Math.floor((SIZE - nw) / 2), y: Math.floor((SIZE - nh) / 2)};
}
export function rgbaToCHW(rgba) {
  const n = SIZE * SIZE;
  if (rgba.length !== 4 * n) throw Error('Invalid RGBA dimensions');
  const data = new Float32Array(3 * n);
  for (let i = 0, j = 0; i < n; i++, j += 4) {
    data[i] = rgba[j] / 255; data[n+i] = rgba[j+1] / 255; data[2*n+i] = rgba[j+2] / 255;
  }
  return data;
}
function iou(a,b) {
  const intersection = Math.max(0, Math.min(a.x2,b.x2)-Math.max(a.x1,b.x1))*Math.max(0, Math.min(a.y2,b.y2)-Math.max(a.y1,b.y1));
  const union = (a.x2-a.x1)*(a.y2-a.y1)+(b.x2-b.x1)*(b.y2-b.y1)-intersection;
  return union > 0 ? intersection/union : 0;
}
export function decode(data, dims, geometry) {
  if (dims.length !== 3 || dims[0] !== 1 || data.length !== dims.reduce((a,b)=>a*b,1)) throw Error('Unsupported YOLO output: '+dims);
  let boxes = [];
  const add = (x1,y1,x2,y2,score) => {
    if ([x1,y1,x2,y2,score].every(Number.isFinite) && score >= CONF && x2>x1 && y2>y1) boxes.push({x1,y1,x2,y2,score});
  };
  if (dims[2] === 6) {
    for (let i=0;i<dims[1];i++) {
      const j=6*i;
      if (data[j+5]===0) add(data[j],data[j+1],data[j+2],data[j+3],data[j+4]);
    }
  } else if (dims[1] === 84) {
    const n=dims[2];
    for(let i=0;i<n;i++){
      const p=data[4*n+i];
      if (!Number.isFinite(p) || p<CONF) continue;
      let other=false;
      for(let c=5;c<84;c++) if(data[c*n+i]>p){other=true;break;}
      if(other) continue;
      const x=data[i],y=data[n+i],w=data[2*n+i],h=data[3*n+i];
      add(x-w/2,y-h/2,x+w/2,y+h/2,p);
    }
    const sorted=boxes.sort((a,b)=>b.score-a.score), kept=[];
    for (const box of sorted) if (kept.every(b=>iou(b,box)<=NMS_IOU)) kept.push(box);
    boxes=kept;
  } else throw Error('Unsupported YOLO output: '+dims);
  const {width,height,scale,x,y}=geometry;
  return boxes.map(b=>({
    x1:clamp((b.x1-x)/scale,0,width)/width, y1:clamp((b.y1-y)/scale,0,height)/height,
    x2:clamp((b.x2-x)/scale,0,width)/width, y2:clamp((b.y2-y)/scale,0,height)/height, score:b.score
  })).filter(b=>b.x2>b.x1&&b.y2>b.y1);
}
export function roiFromPoints(a,b) {
  const x=clamp(Math.min(a.x,b.x),0,1), y=clamp(Math.min(a.y,b.y),0,1);
  const w=clamp(Math.max(a.x,b.x),0,1)-x,h=clamp(Math.max(a.y,b.y),0,1)-y;
  return w>=.03&&h>=.03?{x,y,w,h}:null;
}
// Freeze a padded seat area from a single detected person during preflight.
export function roiFromPerson(boxes) {
  if (boxes.length !== 1) return null;
  const {x1,y1,x2,y2}=boxes[0];
  if (![x1,y1,x2,y2].every(Number.isFinite)||x2<=x1||y2<=y1) return null;
  const w=x2-x1,h=y2-y1;
  return roiFromPoints({x:x1-w*.2,y:y1-h*.2},{x:x2+w*.2,y:y2+h*.2});
}
export function inROI(box,roi) {
  if (!roi) return false;
  const x=(box.x1+box.x2)/2,y=(box.y1+box.y2)/2;
  return x>=roi.x&&x<=roi.x+roi.w&&y>=roi.y&&y<=roi.y+roi.h;
}
export class SeatState {
  state='camera_error'; missingSince=null; lastSample=null;
  update(present,now) {
    if (present == null) {
      this.state='camera_error'; this.missingSince=null;this.lastSample=null;
    } else {
      // Don't treat a suspended tab or a long inference outage as observed absence.
      if(this.lastSample!==null && now-this.lastSample>2000) {
        this.missingSince=null;this.state='camera_error';
      }
      this.lastSample=now;
      if(present) {this.state='present';this.missingSince=null;}
      else {this.missingSince??=now;if(now-this.missingSince>=ABSENCE_MS)this.state='away';}
    }
    return this.state;
  }
}
export class Metrics {
  samples=[]; latencies=[]; missed=0; total=0;
  add(now, ms) {
    this.samples.push(now);this.samples=this.samples.filter(t=>now-t<=5000);
    this.latencies.push(ms);if(this.latencies.length>300)this.latencies.shift();
    this.total++;if(ms>PERIOD_MS)this.missed++;
  }
  snapshot() {
    const n=this.latencies.length, sorted=[...this.latencies].sort((a,b)=>a-b);
    return {frames:this.total,fps:this.samples.length>1?(this.samples.length-1)*1000/(this.samples.at(-1)-this.samples[0]):0,
      mean_ms:n?this.latencies.reduce((a,b)=>a+b,0)/n:0,p95_ms:n?sorted[Math.ceil(.95*n)-1]:0,deadline_misses:this.missed};
  }
}

