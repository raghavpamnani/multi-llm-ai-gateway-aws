import json
from unittest.mock import Mock
import pytest
from fastapi.testclient import TestClient
from gateway.main import create_app, ModelInfo, ChatResponse, Message, Usage
from gateway.agent import calculate


def result(action,argument):
    return ChatResponse(request_id='test',model='openai/a',provider='openai',message=Message(role='assistant',content=json.dumps({'action':action,'argument':argument})),finish_reason='stop',usage=Usage(input_tokens=10,output_tokens=10,total_tokens=20,measurement='provider_tokens'))

def setup():
    provider,store = Mock(),Mock()
    provider.models.return_value = [ModelInfo(id='openai/a',provider='openai',description='a')]
    store.retrieve.return_value = [{'id':'1','document_id':'doc','name':'rates.txt','chunk':1,'excerpt':'Each instance costs 12 per day.'}]
    return TestClient(create_app(provider,store)),provider,store

def test_multistep_retrieve_calculate_answer():
    client,provider,store = setup()
    provider.chat.side_effect = [result('retrieve_documents','instance price'),result('calculator','12 * 3 * 30'),result('final','Three instances for 30 days cost 1080 [1].')]
    response = client.post('/v1/agent/run',json={'model':'openai/a','question':'Find the price and calculate 3 instances for 30 days.'})
    assert response.status_code == 200
    body = response.json()
    assert body['status'] == 'completed'
    assert body['tool_calls'] == 2
    assert body['model_calls'] == 3
    assert body['citations'] == ['1']
    assert body['trace'][3]['output']['result'] == 1080
    assert '1080' in provider.chat.call_args.args[0].messages[1].content
    store.retrieve.assert_called_once_with('instance price')


def test_bound_enforced_even_if_model_ignores_instruction():
    client,provider,store = setup()
    provider.chat.return_value = result('calculator','1+1')
    body = client.post('/v1/agent/run',json={'model':'openai/a','question':'loop','max_tool_calls':1}).json()
    assert body['status'] == 'step_limit'
    assert body['tool_calls'] == 1
    assert provider.chat.call_count == 2


def test_tool_error_recovers_and_no_unsafe_execution():
    client,provider,store = setup()
    provider.chat.side_effect = [result('calculator','__import__("os").system("pwd")'),result('final','Unsupported calculation.')]
    body = client.post('/v1/agent/run',json={'model':'openai/a','question':'calculate'}).json()
    assert body['status'] == 'completed'
    assert body['trace'][1]['status'] == 'error'


def test_invalid_model_output_and_request_bounds():
    client,provider,store = setup()
    provider.chat.return_value = result('delete_documents','all')
    body = client.post('/v1/agent/run',json={'model':'openai/a','question':'delete'}).json()
    assert body['status'] == 'invalid_action'
    assert body['tool_calls'] == 0
    assert client.post('/v1/agent/run',json={'model':'openai/a','question':'hello','max_tool_calls':5}).status_code == 422


def test_retrieval_failure_is_sanitized():
    client,provider,store = setup()
    store.retrieve.side_effect = RuntimeError('private credential')
    provider.chat.side_effect = [result('retrieve_documents','price'),result('final','Retrieval unavailable.')]
    response = client.post('/v1/agent/run',json={'model':'openai/a','question':'prices'})
    assert 'private credential' not in response.text
    assert response.json()['trace'][1]['status'] == 'error'

@pytest.mark.parametrize('expression', ['2**100000','open("file")','1/0','[1,2]','9'*121])
def test_calculator_rejects_unsupported_inputs(expression):
    with pytest.raises((ValueError,ZeroDivisionError,SyntaxError)):
        calculate(expression)
