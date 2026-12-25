from fastapi.testclient import TestClient
from gateway.main import create_app


def test_packaged_web_preserves_api_routes(tmp_path,monkeypatch):
    (tmp_path/'index.html').write_text('<html>Gateway UI</html>')
    monkeypatch.setenv('WEB_DIST',str(tmp_path))
    with TestClient(create_app()) as client:
        assert 'Gateway UI' in client.get('/').text
        assert client.get('/health/live').status_code == 200
        assert client.get('/v1/models').json()[0]['id'] == 'mock-echo'
        assert client.get('/v1/not-an-endpoint').status_code == 404
