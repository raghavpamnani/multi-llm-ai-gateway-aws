"""Allowlisted telemetry: no bodies, URLs, headers, user IDs, or exception messages."""
import json
import os
from contextlib import contextmanager
from time import perf_counter, time
from opentelemetry import trace
from opentelemetry.trace import Status, StatusCode, SpanKind

ROUTES = {'/v1/chat','/v1/models','/v1/metrics','/v1/rag/status','/v1/rag/documents','/v1/rag/query','/v1/agent/run'}

class Telemetry:
    def __init__(self, enabled=None, sink=None, provider=None):
        self.enabled = os.getenv('TELEMETRY_ENABLED','false').lower() == 'true' if enabled is None else enabled
        self.service = os.getenv('OTEL_SERVICE_NAME','ai-gateway')
        self.environment = os.getenv('DEPLOYMENT_ENVIRONMENT','local')
        self.sink = sink if sink is not None else lambda data: print(json.dumps(data,separators=(',',':'),allow_nan=False),flush=True)
        self.provider = provider
        if self.enabled and provider is None:
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
            from opentelemetry.sdk.extension.aws.trace import AwsXRayIdGenerator
            rate = float(os.getenv('TRACE_SAMPLE_RATE','0.1'))
            if not 0 <= rate <= 1:
                raise ValueError('TRACE_SAMPLE_RATE must be between zero and one')
            self.provider = TracerProvider(resource=Resource.create({'service.name':self.service,'deployment.environment.name':self.environment}),
                id_generator=AwsXRayIdGenerator(),sampler=ParentBased(TraceIdRatioBased(rate)))
            endpoint = os.getenv('OTEL_EXPORTER_OTLP_TRACES_ENDPOINT','')
            if endpoint:
                from opentelemetry.sdk.trace.export import BatchSpanProcessor
                from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
                self.provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint,timeout=5)))
        self.tracer = self.provider.get_tracer('gateway') if self.provider else trace.get_tracer('gateway')

    def emit(self,event,values,units,fields):
        if not self.enabled:
            return
        span = trace.get_current_span().get_span_context()
        data = {'_aws':{'Timestamp':int(time()*1000),'CloudWatchMetrics':[{'Namespace':'AIGateway',
            'Dimensions':[['Service','Environment']], 'Metrics':[{'Name':key,'Unit':units.get(key,'Count')} for key in values]}]},
            'Service':self.service,'Environment':self.environment,'event':event,**values,**fields}
        if span.is_valid:
            data['trace_id'] = f'{span.trace_id:032x}'
        try:
            self.sink(data)
        except Exception:
            # Monitoring cannot change successful request behavior.
            pass

    @contextmanager
    def span(self,name,attributes):
        kind = SpanKind.SERVER if name == 'gateway.request' else SpanKind.CLIENT if name == 'model.attempt' else SpanKind.INTERNAL
        with self.tracer.start_as_current_span(name,kind=kind,attributes=attributes,record_exception=False,set_status_on_exception=False) as span:
            try:
                yield span
            except Exception:
                span.set_status(Status(StatusCode.ERROR))
                raise

    def attempt(self,provider,latency,usage,cost,error,fallback):
        live = provider != 'mock'
        values = {'ModelAttempts':1,'ModelErrors':int(error),'ModelLatencyMs':latency,'FallbackAttempts':int(fallback),
                  'InputTokens':usage.input_tokens if usage and live else 0,
                  'OutputTokens':usage.output_tokens if usage and live else 0,
                  'TotalTokens':usage.total_tokens if usage and live else 0,
                  'KnownEstimatedCostUSD':cost if cost is not None else 0,
                  'UnknownCostAttempts':int(cost is None)}
        self.emit('model_attempt',values,{'ModelLatencyMs':'Milliseconds','KnownEstimatedCostUSD':'None'}, {'provider':provider,'outcome':'error' if error else 'success'})
        span = trace.get_current_span()
        for key,value in values.items(): span.set_attribute('gateway.'+key,value)
        if error: span.set_status(Status(StatusCode.ERROR))

    def shutdown(self):
        if self.provider: self.provider.shutdown()


def install(app,telemetry):
    from fastapi import Request
    from starlette.responses import JSONResponse
    @app.middleware('http')
    async def observe(request:Request,call_next):
        if not request.url.path.startswith('/v1'):
            return await call_next(request)
        route = request.url.path if request.url.path in ROUTES else 'other'
        method = request.method if request.method in {'GET','POST','PUT','DELETE','PATCH','OPTIONS','HEAD'} else 'OTHER'
        start = perf_counter()
        with telemetry.span('gateway.request',{'http.route':route,'http.request.method':method}) as span:
            try:
                response = await call_next(request)
            except Exception:
                response = JSONResponse({'detail':'Internal server error'},status_code=500)
            status = response.status_code
            span.set_attribute('http.response.status_code',status)
            if status >= 500: span.set_status(Status(StatusCode.ERROR))
            telemetry.emit('http_request',{'Requests':1,'ServerErrors':int(status>=500),'ClientErrors':int(400<=status<500),
                           'RequestLatencyMs':round((perf_counter()-start)*1000,3)}, {'RequestLatencyMs':'Milliseconds'},
                           {'route':route,'method':method,'status':status})
            return response


class ObservedStore:
    def __init__(self, store, telemetry):
        self.store, self.telemetry = store, telemetry

    def upload(self, document):
        with self.telemetry.span('rag.upload', {}):
            return self.store.upload(document)

    def retrieve(self, question):
        with self.telemetry.span('rag.retrieve', {}) as span:
            sources = self.store.retrieve(question)
            span.set_attribute('gateway.source_count', len(sources))
            return sources
