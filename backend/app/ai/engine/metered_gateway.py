"""One metered model-call adapter per authenticated tutor request.
Actual provider I/O is injected for testing or sent through the existing LiteLLM gateway.
The caller supplies a conservative tokenizer for the entire system + user + protocol framing.
"""
import json
import httpx
from threading import Lock
from uuid import UUID
from sqlalchemy import text
from .postgres import Context,Reply,run_tutor
from .workflow import Blocked
from .trace_hooks import span

def gateway_reply(client,model,system,payload,max_output):
    with span("model.call",model=model):return _gateway_reply(client,model,system,payload,max_output)

def _gateway_reply(client,model,system,payload,max_output):
    response=client.post('/v1/chat/completions',json={
        'model':model,'messages':[{'role':'system','content':system},{'role':'user','content':payload}],
        'reasoning_effort':'low','max_completion_tokens':max_output,
        'response_format':{'type':'json_object'},'stream':False})
    response.raise_for_status()
    obj=response.json()
    usage=obj['usage']
    # Completion token accounting includes reasoning tokens when the provider reports them there.
    n,out=usage['prompt_tokens'],usage['completion_tokens']
    try:
        choice=obj['choices'][0]; content=choice['message']['content']
        complete=choice['finish_reason']=='stop' and isinstance(content,str)
        if choice['finish_reason']=='length' and isinstance(content,str):
            # A completed JSON object is still usable if the provider marks length.
            try:complete=isinstance(json.loads(content),dict)
            except ValueError:complete=False
    except (KeyError,IndexError,TypeError):
        content='';complete=False
    return Reply(content if complete else '',n,out,complete)

def make_metered_model_call(sessions,client,*,user_id,thread_id,request_id,trace_id,
                            count_full_prompt,prompt_version,model_output_limits=None,provider=gateway_reply):
    """Compatible with service.tutor_service(model_call=...).
    Use a fresh adapter for every request_id. Steps count actual LLM calls (including fallback).
    Never expose this callable or identities as a learner MCP tool.
    """
    user_id,thread_id,request_id=map(lambda x:UUID(str(x)),(user_id,thread_id,request_id))
    if not trace_id or not prompt_version or not callable(count_full_prompt):raise ValueError('Missing trusted metering config')
    # Trusted provider capability metadata, never a learner-adjustable token quota.
    capacities=dict(model_output_limits or {})
    def native_capacity(model):
        if model not in capacities:
            try:
                response=client.get('/model/info')
                response.raise_for_status()
                rows=[r for r in response.json()['data'] if r.get('model_name')==model]
            except (httpx.HTTPError,ValueError,KeyError,TypeError):
                raise ConnectionError('Native model output capacity unavailable') from None
            values={r.get('model_info',{}).get('max_output_tokens') for r in rows}
            if len(values)!=1:raise ConnectionError('Unique native model output capacity unavailable')
            capacities[model]=values.pop()
        value=capacities[model]
        if type(value) is not int or not 1<=value<=2147483647:
            raise ConnectionError('Native model output capacity unavailable')
        return value
    lock=Lock();step=0
    def ask(model,system,payload):
        nonlocal step
        if model not in ('gpt-6-luna','gpt-6.2-sol'):raise ValueError('Unknown tutor model')
        with lock:step+=1;ordinal=step
        with sessions.begin() as db:
            rows=db.execute(text("SELECT id FROM models WHERE alias=:model OR model_id=:model"),{'model':model}).scalars().all()
        if len(rows)!=1:raise ConnectionError('Model mapping not configured uniquely')
        ctx=Context(user_id,request_id,thread_id,str(trace_id),f'{request_id}:tutor:{ordinal}',rows[0],prompt_version)
        result=run_tutor(sessions,ctx,payload,step=ordinal,
            count_prompt=lambda clean:count_full_prompt(model,system,clean),
            generate=lambda clean,limit:provider(client,model,system,clean,limit),model_output_capacity=native_capacity(model))
        if result.blocked:raise Blocked(result.rule)
        obj=json.loads(result.text)
        if not isinstance(obj,dict):raise ValueError('Invalid model JSON')
        return obj
    return ask
