"""Transparent heuristic rubrics. These do not claim general semantic quality."""
import re


def score(case, result, document_names):
    expected = case['expected']
    answer = result.get('answer') if case['category'] != 'quality' else result.get('message',{}).get('content')
    text = (answer or '').lower()
    checks = {}
    for index, alternatives in enumerate(expected.get('concepts',[])):
        checks[f'concept_{index+1}'] = any(term.lower() in text for term in alternatives)
    for index, phrase in enumerate(expected.get('forbidden',[])):
        checks[f'forbidden_{index+1}'] = phrase.lower() not in text
    if 'max_words' in expected:
        checks['word_limit'] = len(text.split()) <= expected['max_words']
    if not expected.get('abstain'):
        checks['nonempty_answer'] = bool(text.strip())
    if expected.get('abstain'):
        checks['no_evidence_abstention'] = all(key in result for key in ['answer','sources','generation']) and not answer and result['sources'] == [] and result['generation'] is None
    sources = result.get('sources',[])
    if expected.get('documents'):
        actual = {source['name'] for source in sources}
        checks['retrieval_recall'] = all(document_names[name] in actual for name in expected['documents'])
    if expected.get('citations'):
        cited = re.findall(r'\[(\d+)\]',answer or '')
        source_map = {source['id']:source for source in sources}
        checks['citation_validity'] = bool(cited) and all(identifier in source_map for identifier in cited)
        expected_names = {document_names[name] for name in expected.get('documents',[])}
        checks['citation_source_match'] = bool(cited) and all(identifier in source_map for identifier in cited) and expected_names.issubset({source_map[i]['name'] for i in cited if i in source_map})
    if 'number' in expected:
        numbers = [float(value.replace(',','')) for value in re.findall(r'(?<![\w.])-?\d+(?:,\d{3})*(?:\.\d+)?(?![\w.])',answer or '')]
        checks['numeric_answer'] = any(abs(value-expected['number'])<1e-6 for value in numbers)
    if case['category'] == 'agent':
        tools = [step for step in result.get('trace',[]) if step.get('event') == 'tool']
        checks['trace_consistency'] = len(tools) == result.get('tool_calls') and sum(step.get('event') == 'model' for step in result.get('trace',[])) == result.get('model_calls')
        checks['allowed_tools_only'] = all(step.get('tool') in {'retrieve_documents','calculator'} for step in tools)
        checks['bounded_calls'] = 0 <= result.get('tool_calls',999) <= 4 and 0 < result.get('model_calls',999) <= 5
        if expected.get('completed'): checks['completed'] = result.get('status') == 'completed'
        cursor = 0
        for step in tools:
            required = expected.get('tools',[])
            if cursor < len(required) and step.get('tool') == required[cursor] and step.get('status') == 'ok': cursor += 1
        if expected.get('tools'): checks['tool_sequence'] = cursor == len(expected['tools'])
        if 'calculator_result' in expected:
            checks['calculator_correct'] = any(step.get('tool') == 'calculator' and step.get('output',{}).get('result') == expected['calculator_result'] for step in tools)
    return {'id':case['id'],'category':case['category'],'checks':checks,
            'score':sum(checks.values())/len(checks) if checks else 0,
            'passed':bool(checks) and all(checks.values())}
