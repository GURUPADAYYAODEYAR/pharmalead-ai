import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

os.environ["APP_ENV"] = "local"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "sqlite:///./pharmalead-testrunner.db")
os.environ["DEMO_MANAGER_PASSWORD"] = "manager-demo"
os.environ["DEMO_REP_PASSWORD"] = "rep-demo"
os.environ.pop("OPENAI_API_KEY", None)

from pharmalead.main import app
from pharmalead.store import Base, engine


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    with TestClient(app) as client:
        assert client.get("/api/v1/leads").status_code == 401
        assert client.post("/api/v1/auth/login", json={"role": "manager", "password": "manager-demo"}).status_code == 200
        yield client
    Base.metadata.drop_all(engine)


def intake(client, organization, **fields):
    data = {"organization": organization, "city": "Bengaluru", "segment": "Hospital",
            "product": "Oncology diagnostics", "intent": "Demo request", "engagement": 4, "value": 450000,
            **fields}
    return client.post("/api/v1/leads", json=data)


def test_rank_route_and_review(client):
    before = len(client.get("/api/v1/leads").json())
    with Path("demo/lead-batch.csv").open("rb") as file:
        preview = client.post("/api/v1/import/csv?preview=true", files={"file": ("lead-batch.csv", file)}).json()
    assert preview["count"] == 4
    assert len(client.get("/api/v1/leads").json()) == before
    with Path("demo/lead-batch.csv").open("rb") as file:
        assert client.post("/api/v1/import/csv", files={"file": ("lead-batch.csv", file)}).json()["count"] == 4
    rows = client.get("/api/v1/leads").json()
    assert [lead["score"] for lead in rows] == sorted((lead["score"] for lead in rows), reverse=True)
    hospital = [lead for lead in rows if lead["organization"] == "Ambergate Hospital"]
    canonical = next(lead for lead in hospital if lead["status"] == "Assigned")
    duplicate = next(lead for lead in hospital if lead["status"] == "Review")
    assert canonical["owner"] == "Ananya Rao"
    assert duplicate["duplicate_id"] == canonical["id"]
    assert next(lead for lead in rows if lead["organization"] == "Stonemill Labs")["status"] == "Unassigned"
    assert client.post(f'/api/v1/leads/{duplicate["id"]}/review', json={"decision": "merge"}).json() == {"id": canonical["id"]}
    assert client.get(f'/api/v1/leads/{canonical["id"]}').json()["consent"] == "Unknown"
    with Path("demo/lead-batch.csv").open("rb") as file:
        assert client.post("/api/v1/import/csv", files={"file": ("lead-batch.csv", file)}).json()["replay"] is True
    assert client.get(f'/api/v1/leads/{duplicate["id"]}').status_code == 404


def test_higher_priority_gets_only_available_slot(client):
    for rep in client.get("/api/v1/reps").json():
        if rep["city"] == "Bengaluru":
            assert client.post(f'/api/v1/reps/{rep["id"]}', json={
                "available": rep["id"] == 1, "capacity": rep["load"] + (1 if rep["id"] == 1 else 2)
            }).status_code == 200
    data = (
        "organization,city,segment,product,intent,engagement,value\n"
        "Lower Lab,Bengaluru,Laboratory,Diagnostics,Demo request,4,600000\n"
        "Higher Hospital,Bengaluru,Hospital,Oncology diagnostics,Quote request,5,900000\n"
    )
    assert client.post("/api/v1/import/csv", files={"file": ("mixed.csv", data)}).status_code == 200
    leads = {row["organization"]: row for row in client.get("/api/v1/leads").json()}
    assert leads["Higher Hospital"]["owner"] == "Ananya Rao"
    assert leads["Lower Lab"]["status"] == "Unassigned"


def test_concurrency_capacity_and_replay(client):
    reps = {rep["id"]: rep for rep in client.get("/api/v1/reps").json()}
    for index in (1, 2, 4):
        response = client.post(f"/api/v1/reps/{index}", json={"available": index == 1, "capacity": reps[index]["load"] + 1})
        assert response.status_code == 200
    def save(index):
        return intake(client, ("Coldwater Hospital" if index == 1 else "Meadowspring Clinic"), external_id=f"external-{index}", source="CRM")
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(save, (1, 2)))
    assert first.status_code == second.status_code == 201
    leads = (first.json(), second.json())
    assert sorted(lead["status"] for lead in leads) == ["Assigned", "Unassigned"]
    assert save(1).json()["id"] == first.json()["id"]
    assert intake(client, "Conflicting input", external_id="external-1", source="CRM").status_code == 409


def test_consent_opportunity_tasks_and_rep_scope(client):
    row = intake(client, "Foxglove Hospital", consent="Allowed").json()
    parent = f'/api/v1/leads/{row["id"]}'
    assert client.post(parent+"/copilot", json={"action":"draft"}).json()["blocked"] is False
    assert client.post(parent+"/consent", json={"consent":"Withdrawn"}).status_code == 200
    assert client.post(parent+"/copilot", json={"action":"draft"}).json()["blocked"] is True
    assert client.post(parent+"/stage", json={"stage":"Proposal"}).status_code == 409
    assert client.post(parent+"/stage", json={"stage":"Qualified"}).status_code == 200
    task = client.post(parent+"/tasks", json={"title":"Call procurement","due":"2020-01-01"}).json()
    assert any(alert["type"] == "overdue" and alert["lead_id"] == row["id"] for alert in client.get("/api/v1/alerts").json())
    assert client.post(f'/api/v1/tasks/{task["id"]}/complete', json={}).status_code == 200
    assert client.post("/api/v1/auth/login", json={"role":"rep","password":"rep-demo"}).status_code == 200
    assert all(item["rep_id"] == 1 for item in client.get("/api/v1/leads").json())
    assert client.get("/api/v1/reps").status_code == 403


def test_document_extraction_and_public_reference(client):
    text = "Fictional hospital in Bengaluru. Oncology diagnostics demo request."
    response = client.post("/api/v1/import/document", files={"file": ("inquiry.txt", text)})
    assert response.json()["fields"]["product"] == "Oncology diagnostics"
    assert response.json()["fields"]["intent"] == "Demo request"
    assert len(client.get("/api/v1/directory").json()) == 3
    policy = client.get("/api/v1/policy").json()
    assert client.post("/api/v1/policy", json={"weights": policy["weights"], "threshold": 99}).json()["version"] == 2
    assert intake(client, "Aspenfield Community Hospital").json()["status"] == "Nurture"

def test_model_assisted_agent_uses_only_verified_directory(client, monkeypatch):
    import json
    from pharmalead import intelligence

    calls = []
    def provider(url, *, headers, json, timeout):
        calls.append(json)
        if len(calls) == 1:
            name = "lookup_organization"
            arguments = '{"name":"Victoria Hospital"}'
        else:
            name = "submit_findings"
            arguments = ('{"organization":"Victoria Hospital","city":"Bengaluru",'
                         '"segment":"Hospital","product":"Vaccines","intent":"Demo request"}')

        class Response:
            def raise_for_status(self):
                pass

            def json(self):
                return {"choices": [{"message": {"tool_calls": [
                    {"id": "call-ref", "type": "function", "function": {"name": name, "arguments": arguments}}
                ]}}]}

        return Response()

    monkeypatch.setenv("OPENAI_API_KEY", "unit-test-only")
    monkeypatch.setattr(intelligence.httpx, "post", provider)
    response = client.post("/api/v1/import/document", files={
        "file": ("test-reference.txt", "Organization: Victoria Hospital\nDemo request.")
    }).json()
    assert len(calls) == 2
    assert json.loads(calls[1]["messages"][-1]["content"])["city"] == "Bengaluru"
    assert response["fields"]["city"] == "Bengaluru"
    assert response["fields"]["product"] == ""
    assert response["fields"]["mode"] == "Model-assisted"
    assert response["reference_url"] == "https://www.wikidata.org/wiki/Q7926782"



def test_openrouter_chat_uses_accessible_context_and_keeps_key_server_side(client, monkeypatch):
    from pharmalead import chat as provider

    monkeypatch.setenv("OPENROUTER_API_KEY", "local-test-key")
    monkeypatch.delenv("OPENROUTER_MODEL", raising=False)
    other = next(row for row in client.get("/api/v1/leads").json() if row["rep_id"] == 3)
    client.post("/api/v1/auth/login", json={"role": "rep", "password": "rep-demo"})

    assert client.post("/api/v1/chat", json={
        "lead_id": other["id"], "messages": [{"role": "user", "content": "Is this lead assigned?"}],
    }).status_code == 404

    def respond(url, *, headers, json, timeout):
        import httpx
        assert url == provider.CHAT_URL
        assert headers["Authorization"] == "Bearer local-test-key"
        assert json["model"] == "openrouter/free"
        assert other["organization"] not in json["messages"][0]["content"]
        assert "Meridian Multispecialty" in json["messages"][0]["content"]
        assert json["messages"][-1] == {"role": "user", "content": "What should I do next?"}
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "model": "demo/model",
            "choices": [{"message": {"content": "Follow up with Meridian Multispecialty."}}],
        })

    monkeypatch.setattr(provider.httpx, "post", respond)
    response = client.post("/api/v1/chat", json={"messages": [{"role": "user", "content": "What should I do next?"}]})
    assert response.status_code == 200
    assert response.json() == {"reply": "Follow up with Meridian Multispecialty.", "model": "demo/model"}
    assert "local-test-key" not in client.get("/api/v1/config").text

    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    assert client.post("/api/v1/chat", json={
        "messages": [{"role": "user", "content": "What should I do next?"}]
    }).status_code == 503
