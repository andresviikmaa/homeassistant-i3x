from fastapi.testclient import TestClient


def test_info_returns_success(client: TestClient):
    response = client.get("/info")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "result" in data


def test_namespaces_returns_empty_list(client: TestClient):
    response = client.get("/namespaces")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["result"] == []


def test_objecttypes_returns_empty_list(client: TestClient):
    response = client.get("/objecttypes")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["result"] == []


def test_objects_returns_empty_list(client: TestClient):
    response = client.get("/objects")
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["result"] == []


def test_query_values_not_found(client: TestClient):
    response = client.post("/objects/value", json={"elementIds": ["nonexistent-id"]})
    assert response.status_code == 200
    data = response.json()
    assert "results" in data
    assert data["results"][0]["success"] is False


def test_update_values_not_found(client: TestClient):
    response = client.put(
        "/objects/value",
        json={"updates": [{"elementId": "nonexistent-id", "value": {"value": 42}}]},
    )
    assert response.status_code == 200
    data = response.json()
    assert "results" in data
    assert data["results"][0]["success"] is False


def test_create_subscription_succeeds(client: TestClient):
    response = client.post("/subscriptions", json={"clientId": "test-client"})
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert "subscriptionId" in data["result"]
