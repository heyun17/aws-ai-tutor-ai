"""AI trace hooks. Export only fixed operational metadata, never content."""
from functools import lru_cache, wraps
from inspect import iscoroutinefunction
from contextlib import contextmanager
from contextvars import ContextVar
from uuid import UUID
import logging
import os
import re

try:
    from opentelemetry import trace
    from opentelemetry.context import Context
except ImportError:
    trace = None
try:
    from prometheus_client import Counter
    BLOCKS = Counter('tutor_harness_blocks_total','Blocked requests',['rule'])
    FALSE = Counter('tutor_harness_false_positives_total','Confirmed false positives',['rule'])
except ImportError:
    BLOCKS = FALSE = None

_CONTEXT = ContextVar('harness_trace_context', default={})
_ROOT = ContextVar('harness_trace_root', default=None)
_IDS = {'request_id','trace_id','thread_id','user_id','approval_id','exam_session_id'}
_ATTRS = {'model','rule','task','tool','version','decision'}
_TOKEN = re.compile(r'[a-zA-Z0-9_.:/-]{1,100}\Z')
_LOG = logging.getLogger(__name__)

def _ids(values):
    result = {}
    for key in _IDS:
        try:
            value = UUID(str(values.get(key)))
            if value.int:
                result[key] = str(value)
        except (ValueError, TypeError, AttributeError):
            pass
    return result

@lru_cache(maxsize=1)
def _provider():
    """Initialize on first AI request, not at import or during health checks."""
    mode = os.getenv('OTEL_TRACES_EXPORTER','none').strip().lower()
    if mode == 'none':
        return None
    if mode not in ('console','otlp'):
        _LOG.error('Unsupported AI trace exporter; traces disabled')
        return None
    try:
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.id_generator import RandomIdGenerator
        from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter
        from opentelemetry.sdk.resources import Resource

        class RequestIdGenerator(RandomIdGenerator):
            def generate_trace_id(self):
                value = _CONTEXT.get().get('trace_id')
                return UUID(value).int if value else super().generate_trace_id()

        if mode == 'otlp':
            if not (os.getenv('OTEL_EXPORTER_OTLP_ENDPOINT') or
                    os.getenv('OTEL_EXPORTER_OTLP_TRACES_ENDPOINT')):
                _LOG.error('AI OTLP endpoint missing; traces disabled')
                return None
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            exporter = OTLPSpanExporter()
        else:
            exporter = ConsoleSpanExporter()
        provider = TracerProvider(resource=Resource({
            'service.name': os.getenv('OTEL_SERVICE_NAME','aws-tutor-api')
        }), id_generator=RequestIdGenerator())
        provider.add_span_processor(BatchSpanProcessor(exporter))
        _LOG.info('AI trace exporter configured: %s',mode)
        return provider
    except Exception:
        # Do not expose exporter credentials, URL or underlying exception.
        _LOG.error('AI trace initialization failed; traces disabled')
        return None

@contextmanager
def trace_context(**values):
    ids = {**_CONTEXT.get(), **_ids(values)}
    token = _CONTEXT.set(ids)
    try:
        root = _ROOT.get()
        if root is not None and root == ids.get('trace_id'):
            yield
        else:
            marker = _ROOT.set(ids.get('trace_id') or '')
            try:
                with span('ai.request', _root=True):
                    yield
            finally:
                _ROOT.reset(marker)
    finally:
        _CONTEXT.reset(token)

@contextmanager
def span(name, _root=False, **attrs):
    provider = _provider()
    if provider is None or trace is None:
        yield
        return
    safe = {k:v for k,v in attrs.items()
            if k in _ATTRS and isinstance(v,str) and _TOKEN.fullmatch(v)}
    tracer = provider.get_tracer('aws_ai_tutor.harness')
    with tracer.start_as_current_span(name, context=Context() if _root else None,
                    attributes={**_CONTEXT.get(),**safe},
                    record_exception=False,set_status_on_exception=False) as s:
        try:
            yield
        except Exception:
            s.set_status(trace.Status(trace.StatusCode.ERROR))
            raise

def operation(name, **attrs):
    """Wrap fixed-name operations without recording arguments/return values."""
    def decorate(fn):
        if iscoroutinefunction(fn):
            @wraps(fn)
            async def invoke(*args,**kwargs):
                with span(name,**attrs):
                    return await fn(*args,**kwargs)
        else:
            @wraps(fn)
            def invoke(*args,**kwargs):
                with span(name,**attrs):
                    return fn(*args,**kwargs)
        return invoke
    return decorate

def node(name,fn):
    return operation('graph.'+name)(fn)

def block(rule):
    if BLOCKS:
        BLOCKS.labels(rule).inc()
    with span('harness.block',rule=rule):
        pass

def false_positive(rule):
    if FALSE:
        FALSE.labels(rule).inc()
    with span('harness.false_positive',rule=rule):
        pass
