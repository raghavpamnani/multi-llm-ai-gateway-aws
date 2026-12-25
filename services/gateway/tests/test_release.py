"""Test the exact task-registration renderer used by the release workflow."""
from pathlib import Path
import runpy
import pytest
render = runpy.run_path(str(Path(__file__).resolve().parents[3] / 'scripts/render_task.py'))['render']
IMAGE = '123456789012.dkr.ecr.us-east-1.amazonaws.com/demo@sha256:' + 'a'*64

def test_release_changes_image_and_preserves_runtime_configuration():
    definition = {'family':'demo','revision':3,'taskDefinitionArn':'arn:old','status':'ACTIVE',
        'taskRoleArn':'task','executionRoleArn':'execution','cpu':'512','memory':'1024',
        'containerDefinitions':[{'name':'gateway','image':'old','secrets':[{'name':'OPENAI_API_KEY','valueFrom':'arn:secret'}],
            'environment':[{'name':'RAG_ENABLED','value':'true'}],'healthCheck':{'command':['CMD','check']}}]}
    output = render(definition,IMAGE,'demo')
    assert output['containerDefinitions'][0]['image'] == IMAGE
    assert output['containerDefinitions'][0]['secrets'][0]['valueFrom'] == 'arn:secret'
    assert output['taskRoleArn'] == 'task'
    assert 'revision' not in output and 'taskDefinitionArn' not in output and 'status' not in output

@pytest.mark.parametrize('image,family,containers',[
    ('image:latest','demo',[{'name':'gateway'}]),
    (IMAGE,'wrong',[{'name':'gateway'}]),
    (IMAGE,'demo',[{'name':'other'}]),
    (IMAGE,'demo',[{'name':'gateway'},{'name':'gateway'}]),
])
def test_release_rejects_wrong_target(image,family,containers):
    with pytest.raises(ValueError): render({'family':'demo','containerDefinitions':containers},image,family)
