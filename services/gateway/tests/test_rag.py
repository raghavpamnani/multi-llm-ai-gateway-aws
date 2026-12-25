from unittest.mock import Mock
from fastapi.testclient import TestClient
from gateway.main import create_app, ModelInfo, ChatResponse, Message, Usage
from gateway.rag import Store, Document


def fixture():
    store = Mock()
    provider = Mock()
    provider.models.return_value = [ModelInfo(id='openai/a',provider='openai',description='a')]
    provider.chat.return_value = ChatResponse(request_id='test',model='openai/a',provider='openai',message=Message(role='assistant',content='Fargate runs containers [1].'),finish_reason='stop',usage=Usage(input_tokens=100,output_tokens=10,total_tokens=110,measurement='provider_tokens'))
    store.retrieve.return_value = [{'id':'1','document_id':'doc','name':'guide.txt','chunk':1,'excerpt':'Fargate runs containers.'}]
    return TestClient(create_app(provider,store)),store,provider


def test_grounded_answer_and_citations():
    client,store,provider = fixture()
    response = client.post('/v1/rag/query',json={'question':'What is Fargate?','model':'openai/a'})
    assert response.status_code == 200
    assert response.json()['citations'] == ['1']
    assert response.json()['sources'][0]['name'] == 'guide.txt'
    assert 'untrusted' in provider.chat.call_args.args[0].messages[0].content


def test_no_results_skips_paid_generation():
    client,store,provider = fixture()
    store.retrieve.return_value = []
    assert client.post('/v1/rag/query',json={'question':'unknown','model':'openai/a'}).json()['generation'] is None
    provider.chat.assert_not_called()


def test_invalid_citation_is_flagged():
    client,store,provider = fixture()
    provider.chat.return_value.message.content = 'Unsupported [99]'
    result = client.post('/v1/rag/query',json={'question':'what','model':'openai/a'}).json()
    assert result['citations'] == []
    assert 'invalid' in result['warning']


def test_upload_validation_and_sanitized_failure():
    client,store,provider = fixture()
    assert client.post('/v1/rag/documents',json={'name':'../secret.txt','text':'hello'}).status_code == 422
    assert client.post('/v1/rag/documents',json={'name':'a.pdf','text':'hello'}).status_code == 422
    store.upload.side_effect = RuntimeError('secret credential')
    response = client.post('/v1/rag/documents',json={'name':'a.txt','text':'hello'})
    assert response.status_code == 502
    assert 'secret credential' not in response.text


def test_s3_original_and_atomic_index_document():
    s3,search = Mock(),Mock()
    store = Store(s3,search,'bucket','index')
    result = store.upload(Document(name='guide.txt',text='a'*3000))
    assert result['chunks'] == 3
    assert s3.put_object.call_args.kwargs['Body'] == b'a'*3000
    assert len(search.index.call_args.kwargs['body']['chunks']) == 3


def test_retrieval_returns_provenance_and_nested_query():
    search = Mock()
    search.search.return_value = {'hits':{'hits':[{'_id':'doc','_source':{'name':'a.txt'},'inner_hits':{'chunks':{'hits':{'hits':[{'_source':{'number':2,'text':'evidence'}}]}}}}]}}
    result = Store(Mock(),search,'bucket','index').retrieve('question')
    assert result[0]['excerpt'] == 'evidence'
    assert result[0]['chunk'] == 2
    assert search.search.call_args.kwargs['body']['query']['nested']['path'] == 'chunks'
