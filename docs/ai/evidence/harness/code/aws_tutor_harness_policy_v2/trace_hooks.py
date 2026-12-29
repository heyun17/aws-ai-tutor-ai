"""No prompt/content in telemetry. Host must configure an OpenTelemetry SDK/exporter."""
from functools import wraps
from inspect import iscoroutinefunction
from contextlib import contextmanager
from contextvars import ContextVar
try:
    from opentelemetry import trace
except ImportError:trace=None
try:
    from prometheus_client import Counter
    BLOCKS=Counter('tutor_harness_blocks_total','Blocked requests',['rule'])
    FALSE=Counter('tutor_harness_false_positives_total','Confirmed false positives',['rule'])
except ImportError:BLOCKS=FALSE=None
_CONTEXT=ContextVar('harness_trace_context',default={})
@contextmanager
def trace_context(**values):
    token=_CONTEXT.set({k:str(v) for k,v in values.items() if v is not None})
    try:yield
    finally:_CONTEXT.reset(token)
@contextmanager
def span(name,**attrs):
    if trace is None:yield;return
    with trace.get_tracer('aws_ai_tutor.harness').start_as_current_span(name,record_exception=False,set_status_on_exception=False) as s:
        for k,v in {**_CONTEXT.get(),**attrs}.items():s.set_attribute(k,str(v))
        try:yield
        except Exception:
            s.set_status(trace.Status(trace.StatusCode.ERROR))
            raise
def node(name,fn):
    if iscoroutinefunction(fn):
        @wraps(fn)
        async def invoke(*args,**kwargs):
            with span('graph.'+name):return await fn(*args,**kwargs)
    else:
        @wraps(fn)
        def invoke(*args,**kwargs):
            with span('graph.'+name):return fn(*args,**kwargs)
    return invoke
def block(rule):
    if BLOCKS:BLOCKS.labels(rule).inc()
    with span('harness.block',rule=rule):pass
def false_positive(rule):
    if FALSE:FALSE.labels(rule).inc()
    with span('harness.false_positive',rule=rule):pass
