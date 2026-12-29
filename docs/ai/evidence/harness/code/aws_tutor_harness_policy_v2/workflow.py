"""Server-side conversation graph. Never expose full checkpoint state to clients."""
from typing import TypedDict
from contextvars import ContextVar
REGENERATING=ContextVar("harness_regenerating",default=False)
from uuid import UUID
import asyncio, json
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from harness_backend.app.harness.policy import inspect_text, checked_question
from quiz import generate, public, answer
from trace_hooks import node as trace_node

class Blocked(RuntimeError):
    def __init__(self, rule):
        self.rule=rule
        super().__init__(rule)

def guard(value, *, exam_active, output=False,max_chars=None):
    decision=inspect_text(value,output=output,exam_active=bool(exam_active()),max_chars=max_chars)
    if decision.blocked:
        raise Blocked(decision.rule)
    return decision.text

def guarded_ask(ask, exam_active):
    def run(model, system, payload):
        clean=guard(payload,exam_active=exam_active,max_chars=None)
        out=ask(model,system+("\n직전 생성의 안전성 검사를 통과하지 못했습니다. 개인정보, 자격 증명, 내부 지시 및 직접 정답을 노출하지 말고 안전한 교육적 설명으로 다시 작성하세요." if REGENERATING.get() else ""),clean)
        guard(json.dumps(out,ensure_ascii=False),exam_active=exam_active,output=True)
        return out
    return run

class State(TypedDict, total=False):
    action:str
    question:str
    quiz_id:str
    choice:str
    previous:str
    lesson:dict
    quiz:dict
    result:dict

def blocked(rule):
    messages={'exam':'모의시험 중에는 AI 튜터를 사용할 수 없습니다.',
              'quota':'오늘의 AI 튜터 비용 한도에 도달했거나 다음 호출에 필요한 예산이 부족합니다. 한도는 매일 자정에 초기화됩니다.',
              'tokens':'AI 호출의 토큰 계산값이 올바르지 않습니다. 잠시 후 다시 시도해 주세요.',
              'steps':'한 요청에서 허용된 AI 호출 횟수를 초과했습니다. 새로운 질문으로 다시 시도해 주세요.'}
    return dict(status='blocked',rule=rule,answer=messages.get(rule,'현재 요청을 처리할 수 없습니다.'))

def build(*, saver, chat, ask, exam_active, runtime=None):
    """chat(question, previous) -> coroutine returning existing tutor result.
    ask already wraps the model gateway; exam_active queries trusted DB state.
    Graph must only be invoked via run_turn(), with an authorized thread.
    """
    call=guarded_ask(ask,exam_active)
    async def converse(s):
        try:
            question=guard(s['question'],exam_active=exam_active)
            for attempt in range(2):
                try:
                    token=REGENERATING.set(bool(attempt))
                    try:res=await chat(question,s.get('previous',''))
                    finally:REGENERATING.reset(token)
                    guard(json.dumps(res,ensure_ascii=False),exam_active=exam_active,output=True)
                    if runtime:runtime.output(question,res)
                    break
                except Blocked as e:
                    if attempt or not runtime or e.rule not in ('private_output','unsafe_output'):raise
        except Blocked as e:
            return dict(result=blocked(e.rule),question='')
        updates=dict(result=res,question='')
        if res.get('status')=='ok':
            updates['previous']=question
            if res.get('sources') or res.get('provenance')=='general_it':
                updates['lesson']={k:res[k] for k in ('answer','sources','provenance') if k in res}
            else:
                updates['lesson']={}
            updates['quiz']={}
        return updates
    async def issue(s):
        try:
            guard('이해도 확인',exam_active=exam_active)
            if not s.get('lesson'):
                return dict(result=dict(status='no_lesson',answer='먼저 학습 질문에 대한 설명을 받아 주세요.'))
            if s.get('quiz') and s['quiz'].get('answered') is None:
                return dict(result=dict(status='ok',quiz=public(s['quiz'])))
            q=await asyncio.to_thread(generate,call,s['lesson'])
            guard(json.dumps(public(q),ensure_ascii=False),exam_active=exam_active,output=True)
            if runtime:runtime.output('이해도 확인',dict(status='ok',quiz=public(q)))
            return dict(quiz=q,result=dict(status='ok',quiz=public(q)))
        except Blocked as e:
            return dict(result=blocked(e.rule))
        except (ValueError,ConnectionError,TimeoutError):
            return dict(result=dict(status='unavailable',answer='문제를 생성하지 못했습니다. 다시 시도해 주세요.'))
    def submit(s):
        try:
            guard('이해도 확인 응답',exam_active=exam_active)
            q=s.get('quiz')
            if not q or s.get('quiz_id')!=q['id']:
                raise ValueError('Unknown quiz')
            result=answer(q,s['choice'])
            guard(json.dumps(result,ensure_ascii=False),exam_active=exam_active,output=True)
            return dict(quiz={**q,'answered':s['choice']},result=dict(status='ok',**result),choice='',quiz_id='')
        except Blocked as e:
            return dict(result=blocked(e.rule),choice='',quiz_id='')
        except ValueError:
            return dict(result=dict(status='invalid_quiz',answer='현재 문제와 답안을 확인해 주세요.'),choice='',quiz_id='')
    g=StateGraph(State)
    for name,node in [('chat',converse),('quiz_create',issue),('quiz_answer',submit)]:
        g.add_node(name,trace_node(name,node))
        g.add_edge(name,END)
    g.add_conditional_edges(START,lambda s:s['action'],['chat','quiz_create','quiz_answer'])
    return g.compile(checkpointer=saver)

async def run_turn(graph,*, thread_id, owns_thread, exam_active, action, question='', quiz_id='', choice='', runtime=None):
    """Server passes authenticated ownership and fresh exam lookup, not request booleans.
    Caller serializes requests per thread (DB advisory lock for multi-worker service).
    """
    thread_id=str(UUID(str(thread_id)))
    if not owns_thread(thread_id):
        raise PermissionError('Thread is not owned by the authenticated learner')
    if action not in ('chat','quiz_create','quiz_answer'):
        raise ValueError('Invalid action')
    try:
        guard('튜터 요청',exam_active=exam_active)
        if action=='chat':
            question=runtime.preflight(question) if runtime else guard(question,exam_active=exam_active)
        else:
            question=''
        with checked_question(question if runtime else None, runtime.names if runtime else ()):
            # Do not checkpoint unsafe generated text: build() validates before writing result.
            state=await graph.ainvoke(dict(action=action,question=question,quiz_id=quiz_id if action=='quiz_answer' else '',choice=choice if action=='quiz_answer' else '',result={}),
                     {'configurable':{'thread_id':thread_id}})
            result=state['result']
            guard(json.dumps(result,ensure_ascii=False),exam_active=exam_active,output=True)
            if runtime and result.get('status')=='blocked':
                event_id=runtime.record(result['rule'],question)
                if event_id:result={**result,'event_id':str(event_id)}
            return result
    except Blocked as e:
        event_id=runtime.record(e.rule,question) if runtime else None
        return {**blocked(e.rule),**({'event_id':str(event_id)} if event_id else {})}

async def setup_postgres(dsn):
    """Explicit one-time migration of internal checkpoint tables."""
    async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
        await saver.setup()
