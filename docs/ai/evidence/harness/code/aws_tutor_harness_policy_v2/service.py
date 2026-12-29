"""Composition boundary for the team FastAPI adapter; authenticated IDs come from backend."""
from contextlib import asynccontextmanager
import asyncio
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from workflow import build,guarded_ask,run_turn
from learning import tutor_with_learning
from gateway import ask

@asynccontextmanager
async def tutor_service(dsn,db,client,headers,unit_id,*,owns_thread,exam_active,model_call=None,allow_unmetered_local=False,runtime=None,practice=False):
    # Production model_call should wrap the PostgreSQL usage/audit adapter.
    # Default is gateway-only: intended for isolated local integration tests.
    if model_call is None and not allow_unmetered_local:
        raise ValueError("Supply the metered production model adapter; raw gateway is local only")
    raw=model_call or (lambda model,system,payload:ask(client,model,system,payload))
    if runtime is None and not allow_unmetered_local:
        from guardrail_store import runtime_for_request
        runtime=runtime_for_request(dsn,ask=raw,user_id=headers['x-user-id'],thread_id=headers['x-thread-id'],
            course_id=headers['x-course-id'],request_id=headers['x-request-id'],trace_id=headers['x-trace-id'],practice=practice)
    checked=guarded_ask(raw,exam_active)
    async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
        async def chat(question,previous):
            combined=tutor_with_learning(db,client,headers,unit_id,ask_override=checked,
                                          checkpointer=False,followup=bool(previous),previous=previous)
            out=await combined.ainvoke({'question':question})
            return out['result']
        graph=build(saver=saver,chat=chat,ask=raw,exam_active=exam_active,runtime=runtime)
        async def turn(action,**data):
            # Serialize per thread across workers. Lock connection is separate from saver/database.
            import psycopg
            async with await psycopg.AsyncConnection.connect(dsn,autocommit=True) as lock:
                await lock.execute("SELECT pg_advisory_lock(hashtextextended(%s,0))",(headers['x-thread-id'],))
                try:
                    from trace_hooks import trace_context
                    with trace_context(request_id=headers.get('x-request-id'),thread_id=headers.get('x-thread-id'),
                                       trace_id=headers.get('x-trace-id'),user_id=headers.get('x-user-id')):
                        return await run_turn(graph,thread_id=headers['x-thread-id'],owns_thread=owns_thread,
                                          exam_active=exam_active,action=action,runtime=runtime,**data)
                finally:
                    await lock.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))",(headers['x-thread-id'],))
        yield turn
