"""Two interrupt/resume graphs. Repository methods authorize and atomically apply decisions.
Never call graph.get_state() or expose checkpoint content through learner API.
"""
from typing import TypedDict
from langgraph.graph import StateGraph,START,END
from langgraph.types import interrupt,Command
from .decisions import grade_essay,classify_block
from .workflow import guard,Blocked
import json
from .trace_hooks import node as traced_node

class State(TypedDict,total=False):
    approval_id:str
    assessment:dict
    decision:dict
    result:dict

def build(*,saver,repository,ask,kind):
    """repository contract:
    review_data(approval_id, kind): trusted DB data from submitted snapshot/event; masked
    record_assessment(approval_id, assessment): idempotently persists AI proposal
    apply_decision(approval_id, kind, decision): validates approval authority, persists final
      decision and side effects atomically; repeated calls return the same final result.
    A grade correction implementation must invoke the dedicated MCP only for 'correct'.
    Rule exception implementation must be single-use, approval-bound, and guarded.
    """
    if kind not in ('grade','guardrail'):
        raise ValueError('Unknown review type')
    def assess(s):
        if hasattr(repository,'existing_assessment'):
            existing=repository.existing_assessment(s['approval_id'])
            if existing is not None:return dict(assessment=existing)
        try:
            data=repository.review_data(s['approval_id'],kind)
            result=grade_essay(ask,**data) if kind=='grade' else classify_block(ask,**data)
            if kind=='grade':guard(json.dumps(result,ensure_ascii=False),exam_active=lambda:False,output=True)
        except (ValueError,TimeoutError,ConnectionError,Blocked):
            result={'model':'gpt-6.2-sol','status':'defer','reason':'AI 검토 결과를 확인하지 못했습니다.'}
        stored=repository.record_assessment(s['approval_id'],result)
        return dict(assessment=stored if isinstance(stored,dict) else result)
    def pause(s):
        # Always interrupt, including AI failure and proposals to maintain the result.
        decision=interrupt({'approval_id':s['approval_id'],'kind':kind,'assessment':s['assessment']})
        if not isinstance(decision,dict) or decision.get('approval_id')!=s['approval_id']:
            raise ValueError('Invalid resume')
        return dict(decision=decision)
    def apply(s):
        return dict(result=repository.apply_decision(s['approval_id'],kind,s['decision']),decision={})
    g=StateGraph(State)
    for name,node in [('assess',assess),('pause',pause),('apply',apply)]:g.add_node(name,traced_node(name,node))
    g.add_edge(START,'assess');g.add_edge('assess','pause');g.add_edge('pause','apply');g.add_edge('apply',END)
    return g.compile(checkpointer=saver)

async def start(graph,*,approval_id,thread_id,authorize_start):
    if not authorize_start(approval_id,thread_id):
        raise PermissionError('Not authorized')
    config={'configurable':{'thread_id':str(thread_id)}}
    saved=await graph.aget_state(config)
    if saved.values:
        if saved.values.get('approval_id')!=str(approval_id):
            raise PermissionError('Approval thread mismatch')
        if 'assess' in saved.next:
            result=await graph.ainvoke(None,config)
            return {'status':'pending'} if result.get('__interrupt__') else {'status':'completed','result':result.get('result')}
        return {'status':'pending'} if saved.next else {'status':'completed','result':saved.values.get('result')}
    result=await graph.ainvoke({'approval_id':str(approval_id)},config)
    return {'status':'pending'} if result.get('__interrupt__') else {'status':'completed','result':result.get('result')}

async def resume(graph,*,approval_id,thread_id,decision,authorize_resume):
    """Caller checks instructor assignment in DB and serializes this approval with a lock.
    authorize_resume returns a server-validated decision or raises; never trust body identity.
    """
    value=authorize_resume(approval_id,thread_id,decision)
    config={'configurable':{'thread_id':str(thread_id)}}
    saved=await graph.aget_state(config)
    if saved.values.get('approval_id')!=str(approval_id):
        raise PermissionError('Approval thread mismatch')
    if not saved.next:
        return saved.values.get('result')
    decision_value={**value,'approval_id':str(approval_id)}
    if 'apply' in saved.next:
        # Resume a previously accepted decision after worker/repository failure.
        if saved.values.get('decision')!=decision_value:
            raise PermissionError('Already accepted a different decision')
        result=await graph.ainvoke(None,config)
    elif 'pause' in saved.next:
        result=await graph.ainvoke(Command(resume=decision_value),config)
    else:
        raise ValueError('Approval not waiting for a decision')
    return result.get('result')
