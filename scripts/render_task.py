"""Render a describable ECS definition into a registration payload without secret values."""
import json
import re
import sys


def render(definition, image, family):
    if not re.fullmatch(r'[0-9]+\.dkr\.ecr\.[a-z0-9-]+\.amazonaws\.com/[^@]+@sha256:[a-f0-9]{64}', image):
        raise ValueError('Expected an immutable private ECR image digest')
    if definition.get('family') != family:
        raise ValueError('Unexpected task family')
    allowed = {'family','taskRoleArn','executionRoleArn','networkMode','containerDefinitions','volumes',
               'placementConstraints','requiresCompatibilities','cpu','memory','pidMode','ipcMode',
               'proxyConfiguration','inferenceAccelerators','ephemeralStorage','runtimePlatform'}
    task = {k:v for k,v in definition.items() if k in allowed}
    containers = task.get('containerDefinitions',[])
    matches = [c for c in containers if c.get('name') == 'gateway']
    if len(matches) != 1:
        raise ValueError('Expected exactly one gateway container')
    matches[0]['image'] = image
    return task

if __name__ == '__main__':
    source, image, family, destination = sys.argv[1:]
    with open(source) as stream:
        task = render(json.load(stream),image,family)
    with open(destination,'w') as stream:
        json.dump(task,stream)
