from .trace_hooks import node as trace_node, span
import asyncio,re,uuid,httpx,os,logging
from .quiz_intent import topic_quiz_request, bank_request
_LOG=logging.getLogger(__name__)
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from langgraph.graph import StateGraph,START,END
from typing import TypedDict

class Turn(TypedDict):
    question:str
    result:dict

def route(text):
    t=re.sub(r'\s+','',text)
    if re.search('이의신청|재채점내역',t):return 'appeal_history'
    if topic_quiz_request(text) is not None:return 'rag'
    if bank_request(text):return 'practice_bank'
    if re.search('취약|내가약한|자주틀|많이틀|오답분석',t):return 'weak_sections'
    if re.search('학습이력|학습기록|최근학습|공부기록|어디까지공부|어디까지학습',t):return 'learning_history'
    return 'rag'

async def call(headers,name,args):
    url=os.getenv('MCP_SERVICE_URL') or os.getenv('MCP_URL')
    if not url or not headers.get('Authorization'):raise ConnectionError('MCP endpoint not configured')
    async with httpx.AsyncClient(headers=headers,trust_env=False,timeout=15) as c:
        async with streamable_http_client(url,http_client=c) as (r,w,_):
            async with ClientSession(r,w) as session:
                await session.initialize()
                with span('mcp.call',tool=name):
                    res=await session.call_tool(name,args)
                return res.structuredContent or {}

def render(name,rows):
    if not rows:return {'learning_history':'아직 학습 기록이 없어요.','weak_sections':'현재 제출 기록에서 확인되는 취약 단원이 없어요.','appeal_history':'조회 가능한 이의신청 채점 이력이 없어요.','practice_bank':'이 단원에 연습문제가 없어요.'}[name]
    if name=='learning_history':
        return '최근 학습 기록이에요.\n'+'\n'.join(f"{x['occurred_at'][:16]} · {x['section'] or x['unit']} · {x['event_type']}" for x in rows[:5])
    if name=='weak_sections':
        return '먼저 복습할 내용을 추천할게요.\n'+'\n'.join(f"{x['title']} ({x['code']}) · {x['attempts']}회 중 {x['misses']}회 감점" for x in rows)
    if name=='appeal_history':
        return '이의신청 문항의 채점 이력이에요.\n'+'\n'.join(f"{x['stage']} {'(현재)' if x['is_current'] else ''} {x['score']}/{x['max_score']}점 · {x['reason'] or '사유 없음'}" for x in rows)
    q=rows[0]
    return f"{q['code']} · {q['stem']}"+''.join(f"\n{x['key']}. {x['text']}" for x in q['choices'] or [])

def build(headers,unit_code,rag,appeal_id=None):
    # All identifiers and the authorized unit come from trusted backend context.
    async def learning(s):
        name=route(s['question'])
        def done(text,status):
            return dict(result=dict(answer=text,status=status,attempts=[dict(tool=name,status=status)],sources=[],check=None))
        args={}
        if name=='appeal_history':
            if not appeal_id:return done('이의신청 목록에서 문항을 선택해 주세요.','select_appeal')
            args['appeal_id']=str(uuid.UUID(str(appeal_id)))
        if name=='practice_bank':
            requested=re.search(r'(?:U|제)?(\d{1,2})\s*단원|\bU(\d{2})',s['question'],re.I)
            if requested and int(requested[1] or requested[2])!=int(unit_code[1:]):
                return done('원하는 단원을 먼저 열어 주세요.','select_unit')
            args['unit_code']=unit_code
            args['kind']='essay' if '서술형' in s['question'] else 'mcq'
        try:
            out=await asyncio.wait_for(call(headers,name,args),25)
            if out.get('error',{}).get('code')=='EXAM_ACTIVE':
                return done('시험 중에는 학습 기록과 연습문제를 조회할 수 없어요.','exam_active')
            if out.get('error'):
                code=out['error'].get('code')
                safe_code=code if code in ('FORBIDDEN','DB_UNAVAILABLE','EXAM_ACTIVE') else 'MCP_ERROR'
                _LOG.warning('learning MCP tool=%s error=%s',name,safe_code)
                return done('학습 정보 조회에 실패했어요. 잠시 후 다시 시도해 주세요.','unavailable')
            rows=out['data']
            if name=='practice_bank' and rows:
                kind='essay' if '서술형' in s['question'] else 'mcq'
                rows=[r for r in rows if r['kind']==kind]
            return done(render(name,rows),'ok')
        except Exception as exc:
            _LOG.warning('learning MCP tool=%s failed=%s',name,type(exc).__name__)
            return done('학습 정보 조회에 실패했어요. 잠시 후 다시 시도해 주세요.','unavailable')
    async def explain(s):
        return dict(result=await rag(s['question']))
    g=StateGraph(Turn)
    g.add_node('learning',trace_node('learning',learning))
    g.add_node('explain',trace_node('explain',explain))
    g.add_conditional_edges(START,lambda s:'explain' if route(s['question'])=='rag' else 'learning',['learning','explain'])
    for n in ('learning','explain'):g.add_edge(n,END)
    return g.compile()

def combined(headers,unit_code,tutor,appeal_id=None,*,item=None,followup=False,quiz=False,complex_query=False,previous="",scope_hint=None):
    async def rag(question):
        out=await tutor.ainvoke(dict(question=question,item=item or {},followup=followup,quiz=quiz,complex_query=complex_query,scope_hint=scope_hint,**({'previous':previous,'scope':(item or {}).get('code','')} if previous else {})),
            {'configurable':{'thread_id':headers['x-thread-id']}})
        return out['result']
    return build(headers,unit_code,rag,appeal_id)

def tutor_with_learning(db,client,headers,unit_id,appeal_id=None,review_id=None,focus=None,ask_override=None,checkpointer=None,**turn):
    """Trusted backend supplies authorized headers, unit, review and turn flags."""
    from .integrate import tutor_for_request
    with db.cursor() as cur:
        cur.execute('SELECT code FROM units WHERE id=%s AND course_id=%s',(unit_id,headers['x-course-id']))
        row=cur.fetchone()
    if not row:raise PermissionError('Invalid unit for this course')
    tutor=tutor_for_request(db,client,headers['x-user-id'],unit_id,headers['x-request-id'],review_id,focus,ask_override=ask_override,checkpointer=checkpointer)
    return combined(headers,row[0],tutor,appeal_id,**turn)
