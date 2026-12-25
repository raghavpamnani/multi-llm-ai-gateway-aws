from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from gateway.auth import Cognito
from gateway.main import create_app

@pytest.fixture
def verifier(monkeypatch):
    monkeypatch.setenv('AUTH_ENABLED','true')
    monkeypatch.setenv('COGNITO_CLIENT_ID','client')
    monkeypatch.setenv('COGNITO_ISSUER','https://cognito-idp.us-east-1.amazonaws.com/us-east-1_test')
    monkeypatch.setenv('COGNITO_DOMAIN','https://demo.auth.us-east-1.amazoncognito.com')
    auth = Cognito()
    key = rsa.generate_private_key(public_exponent=65537,key_size=2048)
    auth.keys = Mock()
    auth.keys.get_signing_key_from_jwt.return_value = SimpleNamespace(key=key.public_key())
    return auth,key

def token(auth,key,**overrides):
    now = int(datetime.now(timezone.utc).timestamp())
    return jwt.encode({'iss':auth.issuer,'sub':'user-123','iat':now,'exp':now+900,'token_use':'access','client_id':'client','scope':'gateway/access',**overrides},key,algorithm='RS256',headers={'kid':'test'})

def test_api_requires_access_token_and_public_health_remains(verifier):
    auth,key = verifier
    with TestClient(create_app(auth=auth)) as client:
        assert client.get('/v1/models').status_code == 401
        assert client.get('/health/live').status_code == 200
        assert client.get('/auth/config').json()['enabled'] is True
        assert client.get('/openapi.json').status_code == 404
        assert client.get('/v1/models',headers={'Authorization':'Bearer '+token(auth,key)}).status_code == 200

@pytest.mark.parametrize('claims',[{'token_use':'id'},{'client_id':'other'},{'iss':'https://wrong'},{'exp':1},{'scope':'openid'}])
def test_rejects_wrong_token_claims(verifier,claims):
    auth,key = verifier
    with TestClient(create_app(auth=auth)) as client:
        assert client.get('/v1/models',headers={'Authorization':'Bearer '+token(auth,key,**claims)}).status_code == 401


def test_rejects_wrong_signature(verifier):
    auth,key = verifier
    wrong = rsa.generate_private_key(public_exponent=65537,key_size=2048)
    with TestClient(create_app(auth=auth)) as client:
        assert client.get('/v1/models',headers={'Authorization':'Bearer '+token(auth,wrong)}).status_code == 401

@pytest.mark.parametrize('path',['/v1/metrics','/v1/rag/status','/v1/agent/run'])
def test_shared_resources_require_admin_group(verifier,path):
    auth,key = verifier
    with TestClient(create_app(auth=auth)) as client:
        headers = {'Authorization':'Bearer '+token(auth,key)}
        result = client.post(path,json={},headers=headers) if path.endswith('/run') else client.get(path,headers=headers)
        assert result.status_code == 403
        headers = {'Authorization':'Bearer '+token(auth,key,**{'cognito:groups':['admins']})}
        if path == '/v1/metrics': assert client.get(path,headers=headers).status_code == 200


def test_bad_auth_configuration_fails_closed(monkeypatch):
    monkeypatch.setenv('AUTH_ENABLED','true')
    monkeypatch.delenv('COGNITO_CLIENT_ID',raising=False)
    with pytest.raises(RuntimeError): Cognito()


def test_jwks_failure_denies_access(verifier):
    auth,key = verifier
    auth.keys.get_signing_key_from_jwt.side_effect = jwt.PyJWKClientError('upstream private detail')
    with TestClient(create_app(auth=auth)) as client:
        response = client.get('/v1/models',headers={'Authorization':'Bearer '+token(auth,key)})
        assert response.status_code == 401
        assert 'upstream private detail' not in response.text
