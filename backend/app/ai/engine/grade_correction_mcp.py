"""Dedicated backend-only MCP tool. Actor, approval, and trace come from trusted process scope.
Separate from the learner read-only MCP server; stdio local transport has no public listener.
"""
import asyncio
from datetime import timedelta
import os
import sys
from pathlib import Path
from uuid import UUID
import psycopg

def execute_correction(dsn,*,approval_id,instructor_id,thread_id,request_id,trace_id):
    with psycopg.connect(dsn) as db:
        return db.execute("CALL apply_grade_correction(%s,%s,%s,%s,%s,NULL::jsonb)",
            (approval_id,instructor_id,thread_id,request_id,trace_id)).fetchone()[0]

def server():
    from mcp.server.fastmcp import FastMCP
    dsn=os.environ['CORRECTION_DSN']
    scope={k:UUID(os.environ['CORRECTION_'+k.upper()]) for k in ('approval_id','instructor_id','thread_id','request_id','trace_id')}
    m=FastMCP('AWS Tutor grade correction',log_level='WARNING')
    @m.tool(structured_output=True)
    def correct_grade(approval_id:UUID)->dict[str,object]:
        """Apply the already recorded instructor-approved grade correction for this approval only."""
        if approval_id!=scope['approval_id']:
            raise PermissionError('approval scope mismatch')
        return execute_correction(dsn,**{**scope,'trace_id':str(scope['trace_id'])})
    m.run(transport='stdio')

async def _call(dsn,scope):
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    env={'CORRECTION_DSN':dsn,**{'CORRECTION_'+k.upper():str(v) for k,v in scope.items()}}
    params=StdioServerParameters(command=sys.executable,args=["-m","app.ai.engine.grade_correction_mcp"],env=env)
    async with stdio_client(params) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=timedelta(seconds=20)) as client:
            await client.initialize()
            result=await client.call_tool('correct_grade',{'approval_id':str(scope['approval_id'])})
            if result.isError or not isinstance(result.structuredContent,dict):
                raise RuntimeError('Grade correction MCP did not complete')
            return result.structuredContent

def call_correction(dsn,**scope):
    # LangGraph runs synchronous repository apply nodes in a worker thread.
    return asyncio.run(_call(dsn,scope))
if __name__=='__main__':server()
