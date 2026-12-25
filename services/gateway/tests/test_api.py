import pytest
from fastapi.testclient import TestClient
from gateway.main import create_app


@pytest.fixture
def client():
    with TestClient(create_app()) as client:
        yield client


def test_discover_and_chat(client):
    model = client.get("/v1/models").json()[0]
    assert model["provider"] == "mock"
    payload = {"model": model["id"], "messages": [{"role": "user", "content": "Hello gateway"}]}
    first = client.post("/v1/chat", json=payload)
    assert first.status_code == 200
    body = first.json()
    assert body["message"] == {"role": "assistant", "content": "Mock response: Hello gateway"}
    assert body["usage"] == {"input_tokens": 2, "output_tokens": 4, "total_tokens": 6,
                             "measurement": "mock_whitespace_units"}
    assert body["estimated_cost_usd"] == 0
    second = client.post("/v1/chat", json=payload).json()
    assert first.json()["request_id"] != second.pop("request_id")
    body.pop("request_id")
    for response in (body, second):
        assert response["routing"]["selected_model"] == "mock-echo"
        assert response["routing"]["attempts"][0].pop("latency_ms") >= 0
    assert body == second


def test_latest_user_and_truncation(client):
    response = client.post("/v1/chat", json={"messages": [
        {"role": "user", "content": "old"}, {"role": "assistant", "content": "reply"},
        {"role": "user", "content": "new question"}], "max_output_tokens": 3})
    assert response.status_code == 200
    assert response.json()["message"]["content"] == "Mock response: new"
    assert response.json()["finish_reason"] == "length"


def test_unknown_model(client):
    response = client.post("/v1/chat", json={"model": "unknown", "messages": [{"role": "user", "content": "hi"}]})
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "model_not_found"


@pytest.mark.parametrize("override", [
    {"messages": []}, {"messages": [{"role": "user", "content": " "}]},
    {"messages": [{"role": "tool", "content": "hi"}]},
    {"messages": [{"role": "system", "content": "hi"}]},
    {"messages": [{"role": "user", "content": "x" * 16001}]},
    {"messages": [{"role": "user", "content": "x" * 16000}] * 3},
    {"max_output_tokens": 0}, {"max_output_tokens": 4097}, {"stream": True},
])
def test_invalid_requests(client, override):
    payload = {"messages": [{"role": "user", "content": "hello"}], **override}
    assert client.post("/v1/chat", json=payload).status_code == 422


def test_health_and_openapi(client):
    assert client.get("/health/live").json() == {"status": "ok"}
    assert client.get("/health/ready").status_code == 200
    assert "/v1/chat" in client.get("/openapi.json").json()["paths"]
