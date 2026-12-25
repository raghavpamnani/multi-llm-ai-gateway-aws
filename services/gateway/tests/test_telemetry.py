from unittest.mock import Mock
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from gateway.main import create_app, ModelInfo, ChatRequest, ChatResponse, Message, Usage
from gateway.routing import Router
from gateway.telemetry import Telemetry


def instrumentation():
    events = []
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return Telemetry(enabled=True,sink=events.append,provider=provider),events,exporter


def test_emf_attempt_costs_tokens_unknowns_and_span_privacy():
    telemetry,events,exporter = instrumentation()
    registry = Mock()
    registry.models.return_value = [ModelInfo(id='openai/a',provider='openai',description='a'),ModelInfo(id='bedrock/b',provider='bedrock',description='b')]
    registry.chat.side_effect = [HTTPException(503,detail={'code':'provider_unavailable','message':'PRIVATE ERROR'}),
        ChatResponse(request_id='id',model='bedrock/b',provider='bedrock',message=Message(role='assistant',content='PRIVATE ANSWER'),finish_reason='stop',usage=Usage(input_tokens=10,output_tokens=5,total_tokens=15,measurement='provider_tokens'))]
    router = Router(registry,prices={'bedrock/b':{'input':1,'output':2}},order=[],telemetry=telemetry)
    router.chat(ChatRequest(model='openai/a',allow_fallback=True,messages=[Message(role='user',content='PRIVATE PROMPT')]))
    assert len(events) == 2
    assert events[0]['UnknownCostAttempts'] == 1
    assert events[1]['FallbackAttempts'] == 1
    assert events[1]['TotalTokens'] == 15
    assert events[1]['KnownEstimatedCostUSD'] == pytest.approx(.00002)
    assert events[1]['_aws']['CloudWatchMetrics'][0]['Dimensions'] == [['Service','Environment']]
    assert len(exporter.get_finished_spans()) == 2
    serialized = str(events) + str([s.to_json() for s in exporter.get_finished_spans()])
    assert 'PRIVATE' not in serialized
    telemetry.shutdown()


def test_telemetry_sink_failure_does_not_break_requests():
    telemetry = Telemetry(enabled=True,sink=Mock(side_effect=RuntimeError('sink down')))
    telemetry.emit('test',{'Requests':1},{},{})
    telemetry.shutdown()


def test_http_metrics_include_auth_rejection_without_sensitive_url(monkeypatch):
    import gateway.telemetry as module
    telemetry,events,exporter = instrumentation()
    monkeypatch.setattr(module,'Telemetry',lambda:telemetry)
    auth = Mock(enabled=True)
    auth.verify.side_effect = HTTPException(401,detail='invalid')
    with TestClient(create_app(auth=auth)) as client:
        assert client.get('/v1/models?secret=DO_NOT_LOG',headers={'Authorization':'Bearer DO_NOT_LOG'}).status_code == 401
        assert client.get('/health/live').status_code == 200
    assert len(events) == 1
    assert events[0]['ClientErrors'] == 1
    assert events[0]['route'] == '/v1/models'
    assert events[0]['status'] == 401
    assert 'DO_NOT_LOG' not in str(events)
    assert 'DO_NOT_LOG' not in str([s.to_json() for s in exporter.get_finished_spans()])


def test_mock_units_are_not_reported_as_model_tokens():
    telemetry,events,exporter = instrumentation()
    telemetry.attempt('mock',5,Usage(input_tokens=3,output_tokens=2,total_tokens=5),0,False,False)
    assert events[0]['TotalTokens'] == 0
    assert events[0]['KnownEstimatedCostUSD'] == 0
    telemetry.shutdown()


def test_request_and_model_spans_are_correlated(monkeypatch):
    import gateway.telemetry as module
    telemetry,events,exporter = instrumentation()
    monkeypatch.setattr(module,'Telemetry',lambda:telemetry)
    with TestClient(create_app()) as client:
        response = client.post('/v1/chat',json={'messages':[{'role':'user','content':'DO_NOT_RECORD'}]})
        assert response.status_code == 200
    spans = exporter.get_finished_spans()
    parent = next(s for s in spans if s.name == 'gateway.request')
    child = next(s for s in spans if s.name == 'model.attempt')
    assert child.parent.span_id == parent.context.span_id
    assert child.context.trace_id == parent.context.trace_id
    assert len({event['trace_id'] for event in events}) == 1
    assert 'DO_NOT_RECORD' not in str([s.to_json() for s in spans])


def test_unexpected_errors_are_sanitized_and_counted(monkeypatch):
    import gateway.telemetry as module
    telemetry,events,exporter = instrumentation()
    monkeypatch.setattr(module,'Telemetry',lambda:telemetry)
    registry = Mock()
    registry.models.return_value = [ModelInfo(id='openai/a',provider='openai',description='a')]
    registry.chat.side_effect = RuntimeError('PRIVATE PROVIDER DETAIL')
    with TestClient(create_app(provider=registry)) as client:
        response = client.post('/v1/chat',json={'model':'openai/a','messages':[{'role':'user','content':'DO_NOT_RECORD'}]})
        assert response.status_code == 500
        assert 'PRIVATE' not in response.text
    assert sum(event.get('ServerErrors',0) for event in events) == 1
    assert sum(event.get('ModelErrors',0) for event in events) == 1
    assert 'PRIVATE' not in str(events)
