from unittest.mock import Mock
import pytest
from fastapi import HTTPException
from gateway.main import ChatRequest, ChatResponse, Message, Usage, ModelInfo, create_app
from gateway.routing import Router
from fastapi.testclient import TestClient

A, B = 'openai/a', 'bedrock/b'
def setup_router():
    registry = Mock()
    registry.models.return_value = [ModelInfo(id=A, provider='openai', description='a'), ModelInfo(id=B,provider='bedrock',description='b')]
    return Router(registry, prices={A:{'input':2,'output':4}, B:{'input':1,'output':2}}, order=[A,B])
def query(**kwargs):
    return ChatRequest(model='auto', messages=[Message(role='user',content='hello')], **kwargs)
def reply(model=B):
    return ChatResponse(request_id="test",model=model,provider='bedrock',message=Message(role='assistant',content='yes'),finish_reason='stop',usage=Usage(input_tokens=100,output_tokens=50,total_tokens=150,measurement='provider_tokens'))

def test_cost_policy_and_accounting():
    router = setup_router()
    router.registry.chat.return_value = reply()
    result = router.chat(query(routing_policy='lowest_cost'))
    assert router.registry.chat.call_args.args[0].model == B
    assert result.estimated_cost_usd == pytest.approx(.0002)
    assert result.routing['cost_complete'] is True
    assert router.metrics()['input_tokens'] == 100
    assert router.metrics()['known_estimated_cost_usd'] == pytest.approx(.0002)

@pytest.mark.parametrize('status', [429,503,504])
def test_transient_failure_falls_back_once(status):
    router = setup_router()
    router.registry.chat.side_effect = [HTTPException(status,detail={'code':'provider_timeout'}),reply()]
    result = router.chat(query(allow_fallback=True))
    assert [a['model'] for a in result.routing['attempts']] == [A,B]
    assert result.routing['fallback_used'] is True
    assert result.routing['cost_complete'] is False
    assert router.metrics()['unknown_cost_attempts'] == 1
    assert router.metrics()['attempts'] == 2

@pytest.mark.parametrize('status,code', [(400,'provider_error'),(502,'provider_authentication'),(502,'unsupported_provider_response')])
def test_nontransient_errors_never_fallback(status,code):
    router = setup_router()
    router.registry.chat.side_effect = HTTPException(status,detail={'code':code})
    with pytest.raises(HTTPException): router.chat(query(allow_fallback=True))
    assert router.registry.chat.call_count == 1

def test_fallback_exhausted_and_disabled():
    router = setup_router()
    router.registry.chat.side_effect = HTTPException(503,detail={'code':'provider_unavailable'})
    with pytest.raises(HTTPException) as exc: router.chat(query(allow_fallback=True))
    assert len(exc.value.detail['attempts']) == 2
    router.registry.chat.reset_mock()
    with pytest.raises(HTTPException): router.chat(query())
    assert router.registry.chat.call_count == 1

def test_unpriced_auto_cost_rejected_and_no_mock_fallback():
    router = setup_router()
    router.prices = {}
    with pytest.raises(HTTPException) as exc: router.chat(query(routing_policy='lowest_cost'))
    assert exc.value.status_code == 503
    router.registry.chat.assert_not_called()

def test_failed_usage_is_accounted():
    router = setup_router()
    router.registry.chat.side_effect = HTTPException(502,detail={'code':'empty_provider_response','usage':Usage(input_tokens=10,output_tokens=2,total_tokens=12,measurement='provider_tokens').model_dump()})
    with pytest.raises(HTTPException): router.chat(query())
    assert router.metrics()['input_tokens'] == 10
    assert router.metrics()['known_estimated_cost_usd'] > 0

def test_metrics_endpoint():
    with TestClient(create_app()) as client:
        client.post('/v1/chat',json={'messages':[{'role':'user','content':'hello'}]})
        assert client.get('/v1/metrics').json()['attempts'] == 1

@pytest.mark.parametrize('value', [-1,float('inf'),True])
def test_invalid_rates_rejected(value):
    with pytest.raises(ValueError): Router(Mock(),prices={A:{'input':value,'output':1}})


def test_no_live_candidate_never_routes_to_mock():
    router = setup_router()
    router.registry.models.return_value = [ModelInfo(id='mock-echo',description='demo')]
    with pytest.raises(HTTPException) as error: router.chat(query(allow_fallback=True))
    assert error.value.status_code == 503
    router.registry.chat.assert_not_called()


def test_explicit_request_does_not_switch_without_consent():
    router = setup_router()
    router.registry.chat.side_effect = HTTPException(503,detail={'code':'provider_unavailable'})
    with pytest.raises(HTTPException): router.chat(query().model_copy(update={'model':A}))
    assert router.registry.chat.call_count == 1
