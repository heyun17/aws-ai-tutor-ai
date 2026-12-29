"""Loopback MCP. Only the trusted backend sets scope after student and course authorization."""
import os, secrets, json, logging
from contextvars import ContextVar
from uuid import UUID
import psycopg
from psycopg.rows import dict_row
from starlette.responses import JSONResponse
from starlette.datastructures import Headers
from mcp.server.fastmcp import FastMCP

token=os.environ['MCP_SERVICE_TOKEN']
if len(token)<32: raise RuntimeError('Missing service credential')
ctx=ContextVar('scope')
m=FastMCP('AWS Tutor',stateless_http=True,json_response=True)
inner=m.streamable_http_app()

async def app(scope,receive,send):
    if scope['type']!='http': return await inner(scope,receive,send)
    h=Headers(scope=scope)
    try:
        if not secrets.compare_digest(h.get('authorization','').encode(),('Bearer '+token).encode()) or h.get('x-role')!='student':
            raise ValueError
        data={k:UUID(h['x-'+k.replace('_','-')]) for k in ('user_id','course_id','request_id','thread_id','trace_id')}
    except (ValueError,KeyError):
        return await JSONResponse({'error':{'code':'FORBIDDEN'}},403)(scope,receive,send)
    mark=ctx.set(data)
    try: await inner(scope,receive,send)
    finally: ctx.reset(mark)

def read(tool,sql,**args):
    ids=ctx.get()
    params={**ids,**args}
    out={'request_id':str(ids['request_id'])}
    try:
        from .essay_api import db_dsn
        with psycopg.connect(db_dsn(),connect_timeout=5,row_factory=dict_row) as db:
            db.execute('SET TRANSACTION READ ONLY')
            db.execute("SET LOCAL statement_timeout='4s'")
            if not db.execute("""SELECT 1 FROM chat_sessions c JOIN users u ON u.id=c.user_id
                 JOIN roles r ON r.id=u.role_id JOIN units un ON un.id=c.unit_id
                 WHERE c.id=%(thread_id)s AND c.user_id=%(user_id)s AND un.course_id=%(course_id)s
                   AND u.is_active AND r.name='student'""",params).fetchone():
                out['error']={'code':'FORBIDDEN'}
            elif db.execute("""SELECT 1 FROM exam_sessions WHERE user_id=%(user_id)s
                AND status='open' AND ended_at IS NULL AND (expires_at IS NULL OR expires_at+interval '30 seconds'>now()) LIMIT 1""",params).fetchone():
                out['error']={'code':'EXAM_ACTIVE'}
            else:
                rows=db.execute(sql,params).fetchall()
                out['data']=json.loads(json.dumps(rows,default=str))
    except psycopg.Error:
        out['error']={'code':'DB_UNAVAILABLE'}
    logging.info(json.dumps({**ids,'tool':tool,'status':out.get('error',{}).get('code','ok')},default=str))
    return out

@m.tool()
def learning_history()->dict[str,object]:
    """본인 과정의 최근 학습 이벤트 10건."""
    return read('learning_history',"""SELECT u.code AS unit,s.code AS section,h.event_type,h.occurred_at
      FROM learning_history h JOIN learning_progress p ON p.id=h.progress_id
      JOIN units u ON u.id=p.unit_id LEFT JOIN sections s ON s.id=p.section_id
      WHERE p.user_id=%(user_id)s AND u.course_id=%(course_id)s
      ORDER BY h.occurred_at DESC,h.id LIMIT 10""")

@m.tool()
def weak_sections()->dict[str,object]:
    """현재 유효한 객관식 채점에서 오답 비율이 높은 콘텐츠 5개. 연결 콘텐츠마다 집계."""
    return read('weak_sections',"""SELECT s.code,s.title,count(*) attempts,
      count(*) FILTER(WHERE e.score<e.max_score) AS misses
      FROM exam_questions x JOIN answers a ON a.exam_question_id=x.id
      JOIN evaluations e ON e.answer_id=a.id AND e.is_current
      JOIN questions q ON q.id=x.question_id JOIN question_contents qc ON qc.question_id=q.id
      JOIN sections s ON s.id=qc.section_id JOIN units u ON u.id=s.unit_id
      WHERE x.user_id=%(user_id)s AND q.course_id=%(course_id)s AND u.course_id=q.course_id
      AND q.kind='mcq' AND a.submitted_at IS NOT NULL
      GROUP BY s.id HAVING bool_or(e.score<e.max_score)
      ORDER BY avg((e.score<e.max_score)::int) DESC,misses DESC,s.code LIMIT 5""")

@m.tool()
def practice_bank(unit_code:str,kind:str='mcq')->dict[str,object]:
    """선택 단원의 고정 연습문제 최대 10개. 정답과 해설은 제외."""
    return read('practice_bank',"""SELECT q.code,q.kind,q.stem,
      (SELECT jsonb_agg(jsonb_build_object('key',v->>'key','text',v->>'text') ORDER BY n)
       FROM jsonb_array_elements(CASE WHEN jsonb_typeof(q.choices)='array' THEN q.choices ELSE '[]'::jsonb END)
       WITH ORDINALITY AS c(v,n)) choices
      FROM questions q JOIN units u ON u.id=q.unit_id AND u.course_id=q.course_id
      WHERE u.course_id=%(course_id)s AND u.code=%(unit)s AND q.source_type='manual'
      AND EXISTS (SELECT 1 FROM learning_progress lp WHERE lp.user_id=%(user_id)s
          AND lp.unit_id=u.id AND lp.section_id IS NULL AND lp.completed_at IS NOT NULL)
      AND q.kind::text=%(kind)s AND q.code ~ '^U[0-9]{2}-[QE][0-9]{2}$' ORDER BY q.code LIMIT 10""",unit=unit_code,kind=kind)

@m.tool()
def appeal_history(appeal_id:UUID)->dict[str,object]:
    """본인이 접수한 서술형 이의신청의 원답안과 채점 내역."""
    return read('appeal_history',"""SELECT x.snapshot->>'stem' stem,a.response,e.stage,e.score,e.max_score,e.reason,e.is_current,
       (SELECT jsonb_agg(jsonb_build_object('criterion',d.criterion_code,'score',d.score,'points',d.points,'evidence',d.evidence)
        ORDER BY d.criterion_code) FROM evaluation_details d WHERE d.evaluation_id=e.id) AS details
       FROM appeals p JOIN answers a ON a.id=p.answer_id JOIN exam_questions x ON x.id=a.exam_question_id
       JOIN questions q ON q.id=x.question_id JOIN evaluations e ON e.answer_id=a.id
       WHERE p.id=%(appeal)s AND x.user_id=%(user_id)s AND p.user_id=x.user_id AND q.kind='essay'
       AND p.course_id=%(course_id)s AND q.course_id=p.course_id ORDER BY e.created_at""",appeal=appeal_id)

if __name__=='__main__':
    import uvicorn
    uvicorn.run(app,host='127.0.0.1',port=8001,log_level='warning',access_log=False)
