"""Run with Python 3.12; OTLP test uses a loopback receiver, not AWS or AI."""
import asyncio
import contextlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import importlib.util
import io
import json
import os
from pathlib import Path
import threading
import unittest
from unittest.mock import patch
from uuid import uuid4

source=Path(__file__).resolve().parents[2]/'app/ai/engine/trace_hooks.py'
spec=importlib.util.spec_from_file_location('trace_hooks',source)
h=importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)
try:
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
    SDK=True
except ImportError:
    SDK=False

class TestTracing(unittest.TestCase):
    def tearDown(self):
        if h._provider.cache_info().currsize:
            p=h._provider()
            if p:p.shutdown()
        h._provider.cache_clear()

    def test_disabled(self):
        with patch.dict(os.environ,{'OTEL_TRACES_EXPORTER':'none'}):
            h._provider.cache_clear()
            with h.trace_context(trace_id=uuid4()):
                with h.span('model.call',model='gpt-6-luna'):
                    self.assertEqual(h._CONTEXT.get().keys(),{'trace_id'})
            self.assertEqual(h._CONTEXT.get(),{})
            self.assertIsNone(h._provider())

    def test_invalid_config(self):
        with patch.dict(os.environ,{'OTEL_TRACES_EXPORTER':'invalid'}):
            h._provider.cache_clear()
            self.assertIsNone(h._provider())

    @unittest.skipUnless(SDK,'Install backend/requirements.txt for actual SDK')
    def test_console(self):
        out=io.StringIO()
        trace_id,request,thread,user,approval,exam=[uuid4() for _ in range(6)]
        ids=dict(trace_id=trace_id,request_id=request,thread_id=thread,user_id=user,
                 approval_id=approval,exam_session_id=exam)
        @h.operation('rag.embed',model='global.cohere.embed-v4:0')
        def embed_fn(text):return [1]
        @h.operation('graph.lookup')
        async def lookup():
            await asyncio.to_thread(embed_fn,'PRIVATE_TEXT')
            with h.span('rag.search',body='PRIVATE_BODY'):pass
        with patch.dict(os.environ,{'OTEL_TRACES_EXPORTER':'console'}), contextlib.redirect_stdout(out):
            h._provider.cache_clear()
            with h.trace_context(**ids):
                with h.trace_context(**ids):
                    asyncio.run(lookup())
                try:
                    with h.span('model.call',model='gpt-6.2-sol',prompt='PRIVATE_PROMPT'):
                        raise RuntimeError('PRIVATE_ERROR')
                except RuntimeError:pass
                h.block('learning_scope')
                h.false_positive('learning_scope')
            self.assertTrue(h._provider().force_flush(timeout_millis=5000))
        result=out.getvalue()
        self.assertNotIn('PRIVATE_',result)
        spans=[]
        decoder=json.JSONDecoder()
        while result.strip():
            value,end=decoder.raw_decode(result.lstrip())
            result=result.lstrip()[end:]
            spans.append(value)
        names={s['name']:s for s in spans}
        self.assertEqual(set(names),{'ai.request','graph.lookup','rag.embed','rag.search','model.call','harness.block','harness.false_positive'})
        self.assertEqual(len(spans),7)
        for s in spans:
            self.assertEqual(int(s['context']['trace_id'],16),trace_id.int)
            for k,v in ids.items():self.assertEqual(s['attributes'][k],str(v))
        self.assertEqual(names['rag.embed']['parent_id'],names['graph.lookup']['context']['span_id'])
        self.assertEqual(names['model.call']['status']['status_code'],'ERROR')
        self.assertFalse(names['model.call']['events'])
        self.assertEqual(h._CONTEXT.get(),{})

    @unittest.skipUnless(SDK,'Install backend/requirements.txt for actual SDK')
    def test_otlp(self):
        received=[]
        class Receiver(BaseHTTPRequestHandler):
            def do_POST(self):
                received.append((self.path,self.rfile.read(int(self.headers['Content-Length']))))
                self.send_response(200)
                self.send_header('Content-Length','0')
                self.end_headers()
            def log_message(self,*args):pass
        server=HTTPServer(('127.0.0.1',0),Receiver)
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        tid=uuid4()
        try:
            env={k:v for k,v in os.environ.items() if not k.startswith('OTEL_')}
            env.update(OTEL_TRACES_EXPORTER='otlp',OTEL_EXPORTER_OTLP_ENDPOINT=f'http://127.0.0.1:{server.server_port}',
                       OTEL_SERVICE_NAME='aws-tutor-local-test')
            with patch.dict(os.environ,env,clear=True):
                h._provider.cache_clear()
                with h.trace_context(trace_id=tid):
                    with h.span('harness.judge',task='learning_scope'):pass
                self.assertTrue(h._provider().force_flush(timeout_millis=5000))
                h._provider().shutdown()
                h._provider.cache_clear()
            self.assertTrue(received)
            self.assertEqual({r[0] for r in received},{'/v1/traces'})
            spans=[]
            for _,body in received:
                data=ExportTraceServiceRequest.FromString(body)
                for resource in data.resource_spans:
                    for scope in resource.scope_spans:spans.extend(scope.spans)
            self.assertEqual({s.name for s in spans},{'ai.request','harness.judge'})
            self.assertTrue(all(s.trace_id==tid.bytes for s in spans))
        finally:
            server.shutdown()
            server.server_close()
            worker.join()

if __name__=='__main__':
    unittest.main(verbosity=2)
