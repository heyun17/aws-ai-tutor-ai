"""Composition boundary for the team FastAPI adapter; authenticated IDs come from backend."""
from contextlib import asynccontextmanager
import asyncio,re
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from .workflow import build,guarded_ask,run_turn
from .learning import tutor_with_learning
from .quiz_intent import lesson_quiz_request,topic_quiz_request
from .gateway import ask

@asynccontextmanager
async def tutor_service(dsn,db,client,headers,unit_id,*,owns_thread,exam_active,model_call=None,allow_unmetered_local=False,runtime=None,practice=False,exception_rule=None,replay=False):
    # Production model_call should wrap the PostgreSQL usage/audit adapter.
    # Default is gateway-only: intended for isolated local integration tests.
    if model_call is None and not allow_unmetered_local:
        raise ValueError("Supply the metered production model adapter; raw gateway is local only")
    raw=model_call or (lambda model,system,payload:ask(client,model,system,payload))
    if runtime is None and not allow_unmetered_local:
        from .guardrail_store import runtime_for_request
        runtime=runtime_for_request(dsn,ask=raw,user_id=headers['x-user-id'],thread_id=headers['x-thread-id'],
            course_id=headers['x-course-id'],request_id=headers['x-request-id'],trace_id=headers['x-trace-id'],practice=practice,exception_rule=exception_rule)
    checked=guarded_ask(raw,exam_active)
    @asynccontextmanager
    async def replay_saver():
        from langgraph.checkpoint.memory import InMemorySaver
        yield InMemorySaver()
    async with (replay_saver() if replay else AsyncPostgresSaver.from_conn_string(dsn)) as saver:
        async def chat(question,previous,scope_hint):
            combined=tutor_with_learning(db,client,headers,unit_id,ask_override=checked,
                                          checkpointer=False,followup=bool(previous),previous=previous,scope_hint=scope_hint)
            out=await combined.ainvoke({'question':question})
            return out['result']
        graph=build(saver=saver,chat=chat,ask=raw,exam_active=exam_active,runtime=runtime)
        async def turn(action,**data):
            # Serialize per thread across workers. Lock connection is separate from saver/database.
            import psycopg
            async with await psycopg.AsyncConnection.connect(dsn,autocommit=True) as lock:
                await lock.execute("SELECT pg_advisory_lock(hashtextextended(%s,0))",(headers['x-thread-id'],))
                try:
                    from .trace_hooks import trace_context
                    if action=='chat':
                        text=data.get('question','').strip()
                        if not replay and re.fullmatch(r'(?:AI\s*)?이해도\s*확인(?:\s*문제)?(?:\s*(?:내줘|만들어\s*줘|해줘|해주세요|문제\s*내줘))?[.!?]?',text,re.I):
                            action='quiz_create'
                        elif not replay and lesson_quiz_request(text):
                            action='quiz_create'
                        elif topic_quiz_request(text) is not None:
                            action='quiz_topic'
                        elif not replay and re.fullmatch(r'(?:정답\s*)?[A-Da-d][.!]?',text):
                            state=await graph.aget_state({'configurable':{'thread_id':headers['x-thread-id']}})
                            quiz=state.values.get('quiz') or {}
                            if quiz and quiz.get('answered') is None:
                                action='quiz_answer'
                                data.update(quiz_id=quiz['id'],choice=re.search(r'[A-Da-d]',text)[0].upper())
                    with trace_context(request_id=headers.get('x-request-id'),thread_id=headers.get('x-thread-id'),
                                       trace_id=headers.get('x-trace-id'),user_id=headers.get('x-user-id')):
                        return await run_turn(graph,thread_id=headers['x-thread-id'],owns_thread=owns_thread,
                                          exam_active=exam_active,action=action,runtime=runtime,**data)
                finally:
                    await lock.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))",(headers['x-thread-id'],))
        yield turn
