"""Transaction-scoped service. Caller supplies authenticated identity and psycopg connection."""
from datetime import datetime, timezone, timedelta
from uuid import UUID
import math

STATES = {'present','away','camera_error','inference_error'}
def utc(): return datetime.now(timezone.utc)
def timestamp(value):
    if value is None: return None
    t = datetime.fromisoformat(value.replace('Z','+00:00')) if isinstance(value,str) else value
    if t.tzinfo is None: raise ValueError('timezone required')
    return t.astimezone(timezone.utc)

def effective(row, now):
    if any(row.get(k) is None or now-row[k]>=timedelta(seconds=30) for k in ('screen_received_at','vision_received_at')): return 'disconnected'
    if row['state']=='camera_error': return 'camera_error'
    if row['state']=='inference_error' or row.get('last_inference_at') is None or now-row['last_inference_at']>=timedelta(seconds=15): return 'inference_error'
    return row['state']

def color(state): return {'present':'blue','away':'red'}.get(state,'gray')

class VisionService:
    def __init__(self, conn): self.conn=conn
    def _lock(self, cur, exam, user=None):
        cur.execute('SELECT user_id, started_at, ended_at, expires_at FROM exam_sessions WHERE id=%s FOR UPDATE',(exam,))
        r=cur.fetchone()
        if not r or (user is not None and str(r['user_id'])!=str(user)): raise PermissionError('exam ownership')
        if r['started_at'] is None or r['ended_at'] is not None or (r['expires_at'] and r['expires_at']<=utc()): raise ValueError('exam closed or not started')
        return r
    def _record(self, cur, exam, now, started):
        cur.execute('SELECT * FROM vision_status WHERE exam_session_id=%s',(exam,)); r=cur.fetchone()
        if not r: return None
        state=effective(r,now)
        if started is not None and r['model_version']:
            cur.execute('SELECT state FROM vision_events WHERE exam_session_id=%s ORDER BY occurred_at DESC, created_at DESC,id DESC LIMIT 1',(exam,)); last=cur.fetchone()
            if not last or last['state']!=state:
                cur.execute('INSERT INTO vision_events(exam_session_id,state,model_version,fps,last_inference_at,sent_at,confidence,occurred_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',(exam,state,r['model_version'],r['fps'],r['last_inference_at'],r['sent_at'],r['confidence'],now))
        return {'exam_session_id':str(exam),'state':state,'color':color(state),'ready':state=='present'}
    def receive(self, exam, user, payload=None):
        from psycopg.rows import dict_row
        exam=UUID(str(exam)); user=UUID(str(user))
        with self.conn.transaction(), self.conn.cursor(row_factory=dict_row) as cur:
            session=self._lock(cur,exam,user); now=utc()
            if payload is None:
                cur.execute("INSERT INTO vision_status(exam_session_id,state,screen_received_at) VALUES (%s,'disconnected',%s) ON CONFLICT(exam_session_id) DO UPDATE SET screen_received_at=EXCLUDED.screen_received_at",(exam,now))
            else:
                if UUID(str(payload['exam_session_id']))!=exam: raise ValueError('session mismatch')
                state=payload['state']; model=payload['model_version']; fps=float(payload['fps']); conf=payload.get('confidence'); sent=timestamp(payload['sent_at']); inf=timestamp(payload.get('last_inference_at'))
                if state not in STATES or not isinstance(model,str) or not model.strip() or len(model)>100 or not math.isfinite(fps) or not 0<=fps<=1000: raise ValueError('invalid payload')
                if conf is not None and not 0<=float(conf)<=1: raise ValueError('invalid confidence')
                if sent is None or sent>now+timedelta(seconds=5) or (inf and inf>sent): raise ValueError('invalid timestamps')
                if now-sent>timedelta(seconds=30): raise ValueError('expired packet')
                cur.execute('''INSERT INTO vision_status(exam_session_id,state,vision_received_at,model_version,fps,last_inference_at,sent_at,confidence)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(exam_session_id) DO UPDATE SET state=EXCLUDED.state,vision_received_at=EXCLUDED.vision_received_at,model_version=EXCLUDED.model_version,fps=EXCLUDED.fps,last_inference_at=EXCLUDED.last_inference_at,sent_at=EXCLUDED.sent_at,confidence=EXCLUDED.confidence WHERE vision_status.sent_at IS NULL OR vision_status.sent_at<EXCLUDED.sent_at''',(exam,state,now,model,fps,inf,sent,conf))
            return self._record(cur,exam,now,session['started_at'])
    def sweep(self):
        """Internal scheduler only; invoke every 5 seconds. No public authorization here."""
        from psycopg.rows import dict_row
        with self.conn.transaction(), self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute('SELECT e.id FROM exam_sessions e JOIN vision_status v ON v.exam_session_id=e.id WHERE e.ended_at IS NULL AND e.started_at IS NOT NULL AND (e.expires_at IS NULL OR e.expires_at>now()) ORDER BY e.id FOR UPDATE OF e SKIP LOCKED')
            ids=[r['id'] for r in cur.fetchall()]; now=utc()
            return [self._record(cur,i,now,now) for i in ids]
