"""Backend-only, read-only MCP for an assigned instructor's essay appeal.
Authenticated identity is scoped by the backend process, not supplied by the model.
No external listener, write tools, or raw data in logs.
"""
import asyncio
from datetime import timedelta
import json
import os
import sys
from pathlib import Path
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

def read_review(dsn, *, approval_id, instructor_id, thread_id):
    from .grade_review_store import _SCOPE
    from .workflow import guard
    with psycopg.connect(dsn,row_factory=dict_row) as db:
        db.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        db.execute("SET LOCAL statement_timeout='5s'")
        row=db.execute(_SCOPE,(approval_id,instructor_id,thread_id)).fetchone()
        if not row:
            raise PermissionError('Not the assigned instructor')
        snap=row['snapshot']
        if not isinstance(snap.get('rubric'),list) or not snap['rubric']:
            raise ValueError('Missing issue-time rubric')
        initial=db.execute("""SELECT id,score,max_score,reason FROM evaluations
            WHERE answer_id=%s AND stage='initial'""",(row['answer_id'],)).fetchone()
        if not initial:
            raise ValueError('Missing initial evaluation')
        details=db.execute("""SELECT criterion_code AS code,points,score,evidence FROM evaluation_details
            WHERE evaluation_id=%s ORDER BY criterion_code""",(initial['id'],)).fetchall()
        if {r['code'] for r in details}!={r['code'] for r in snap['rubric']}:
            raise ValueError('Initial rubric mismatch')
        initial=dict(initial,criteria=details)
        initial.pop('id')
        # Mask PII before it can enter a model payload; refuse unsafe content.
        answer=guard(row['response'],exam_active=lambda:False)
        payload=dict(stem=snap['stem'],answer=answer,rubric=snap['rubric'],
                     model_answer=snap.get('model_answer') or '',initial_grade=initial)
        return json.loads(guard(json.dumps(payload,ensure_ascii=False,default=str),
                                exam_active=lambda:False,max_chars=None))

def server():
    from mcp.server.fastmcp import FastMCP
    dsn=os.environ['REVIEW_DSN']
    scope={k:UUID(os.environ['REVIEW_'+k.upper()]) for k in ('approval_id','instructor_id','thread_id')}
    m=FastMCP('AWS Tutor grade review read-only',log_level='WARNING')
    @m.tool(structured_output=True)
    def read_essay_review(approval_id:UUID)->dict[str,object]:
        """Read the original answer, immutable rubric and initial grade for this assigned appeal."""
        if approval_id!=scope['approval_id']:
            return {'error':'FORBIDDEN'}
        try:return read_review(dsn,**scope)
        except Exception:
            # Do not expose DB exceptions, answer text or credentials to a caller/log.
            return {'error':'REVIEW_UNAVAILABLE'}
    m.run(transport='stdio')

async def _call(dsn,scope,*,requested_id=None):
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    env={'REVIEW_DSN':dsn,**{'REVIEW_'+k.upper():str(v) for k,v in scope.items()}}
    params=StdioServerParameters(command=sys.executable,args=["-m","app.ai.engine.grade_review_mcp"],env=env)
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=timedelta(seconds=20)) as client:
            await client.initialize()
            result=await client.call_tool('read_essay_review',{'approval_id':str(requested_id or scope['approval_id'])})
    if result.isError or not isinstance(result.structuredContent,dict) or 'error' in result.structuredContent:
        raise ConnectionError('Essay review MCP unavailable')
    return result.structuredContent

def call_review(dsn,**scope):
    try:return asyncio.run(_call(dsn,scope))
    except Exception:raise ConnectionError('Essay review MCP unavailable') from None

if __name__=='__main__':server()
