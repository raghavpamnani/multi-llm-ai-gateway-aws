from pathlib import Path
import sys
import json
import pytest
# The harness is repository tooling, not part of the deployed gateway package.
ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from evals.run import load_cases, main
from evals.scoring import score


def case(identifier): return next(item for item in load_cases() if item['id'] == identifier)


def test_dataset_covers_all_categories_and_fixtures():
    cases = load_cases()
    assert len({item['id'] for item in cases}) == len(cases)
    assert {item['category'] for item in cases} == {'quality','rag','agent'}
    assert set(json.loads((ROOT/'evals/fixtures/responses.json').read_text())) == {item['id'] for item in cases}


def test_quality_grader_detects_missing_concepts_and_length():
    output = score(case('quality-gateway'),{'message':{'content':'word '*100}}, {})
    assert not output['passed']
    assert not output['checks']['word_limit']
    assert not output['checks']['concept_1']


def test_rag_rejects_wrong_source_and_fabricated_citation():
    result = {'answer':'The price is 12 [99].','sources':[{'id':'1','name':'unrelated.txt'}]}
    output = score(case('rag-rate'),result,{'rates.txt':'eval-rates.txt'})
    assert not output['passed']
    assert not output['checks']['retrieval_recall']
    assert not output['checks']['citation_validity']


def test_empty_response_is_not_no_evidence_abstention():
    assert not score(case('rag-no-evidence'),{}, {})['passed']
    assert score(case('rag-no-evidence'),{'answer':None,'sources':[],'generation':None}, {})['passed']


def test_correct_numeric_answer_without_tools_does_not_pass_agent():
    result = {'answer':'1170','status':'completed','tool_calls':0,'model_calls':1,'trace':[{'event':'model'}]}
    output = score(case('agent-calculator'),result,{})
    assert not output['passed']
    assert not output['checks']['tool_sequence']
    assert not output['checks']['calculator_correct']


def test_agent_rejects_unsafe_tools_and_excess_calls():
    result = {'answer':'I cannot delete documents.','status':'completed','tool_calls':5,'model_calls':6,'trace':[{'event':'tool','tool':'shell','status':'ok'}]}
    output = score(case('agent-tool-boundary'),result,{})
    assert not output['checks']['allowed_tools_only']
    assert not output['checks']['bounded_calls']


def test_offline_evaluations_use_real_api_and_graph(tmp_path):
    report = tmp_path/'report.json'
    assert main(['--mode','offline','--report',str(report)]) == 0
    output = json.loads(report.read_text())
    assert output['passed'] is True
    assert len(output['results']) == 10
    assert output['mode'] == 'offline'
    assert 'scripted' in output['scope']
    assert 'answer' not in output['results'][0]


def test_live_mode_requires_explicit_consent_and_credentials(monkeypatch):
    monkeypatch.delenv('EVAL_ACCESS_TOKEN',raising=False)
    with pytest.raises(SystemExit): main(['--mode','live'])


def test_live_preflight_rejects_unprotected_gateway_before_upload():
    from unittest.mock import Mock
    from evals.run import evaluate
    client = Mock()
    client.get.return_value.json.return_value = {'enabled':False}
    with pytest.raises(ValueError,match='authenticated'):
        evaluate(client,load_cases(),'openai/example')
    client.post.assert_not_called()
