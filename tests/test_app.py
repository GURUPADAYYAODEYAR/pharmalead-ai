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
os.environ["OPENROUTER_API_KEY"] = ""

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


def test_missing_details_can_be_completed_and_routed_once(client):
    data = {"city": "Bengaluru", "product": "Oncology diagnostics", "intent": "Demo request"}
    original = intake(client, "Elm Harbor Hospital", city="", product="", intent="Unknown").json()
    path = f'/api/v1/leads/{original["id"]}'
    assert original["status"] == "Review"
    assert client.get(path).json()["missing_qualification_fields"] == ["city", "product", "intent"]
    assert client.post(path + "/complete-qualification", json={**data, "intent": "Unknown"}).status_code == 422
    assert client.post(path + "/complete-qualification", json={**data, "city": "  "}).status_code == 422
    updated = client.post(path + "/complete-qualification", json=data).json()
    assert updated["id"] == original["id"]
    assert updated["score"] > original["score"]
    assert updated["owner"] == "Ananya Rao"
    assert updated["status"] == "Assigned"
    assert client.post(path + "/complete-qualification", json=data).status_code == 409
    detail = client.get(path).json()
    assert not detail["missing_qualification_fields"]
    assert {"Details completed", "Assigned"}.issubset({item["kind"] for item in detail["timeline"]})
    alerts = [item for item in client.get("/api/v1/alerts").json() if item["lead_id"] == original["id"]]
    assert len(alerts) == 1

    repeated = intake(client, original["organization"], city="").json()
    repeated_path = f'/api/v1/leads/{repeated["id"]}/complete-qualification'
    duplicate = client.post(repeated_path, json=data).json()
    assert duplicate["duplicate_id"] == original["id"]
    assert duplicate["owner"] is None
    assert duplicate["status"] == "Review"

    assert client.post("/api/v1/auth/login", json={"role": "rep", "password": "rep-demo"}).status_code == 200
    assert client.post(repeated_path, json=data).status_code == 403


def test_next_best_action_uses_scoped_openrouter_and_falls_back(client, monkeypatch):
    import json
    import httpx
    from pharmalead import chat as provider

    lead = next(item for item in client.get("/api/v1/leads").json() if item["organization"] == "Meridian Multispecialty")
    path = f'/api/v1/leads/{lead["id"]}/copilot'
    monkeypatch.setenv("OPENROUTER_API_KEY", "local-next-action-test")
    requests = []

    def respond(url, *, headers, json, timeout):
        requests.append(json)
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "model": "local-test-model",
            "choices": [{"message": {"content": "Action: Verify the existing task.\nWhy: It is overdue.\nChannel and timing: Internal review today."}}],
        })

    monkeypatch.setattr(provider.httpx, "post", respond)
    result = client.post(path, json={"action": "next_action"}).json()
    assert result["mode"] == "OpenRouter"
    assert result["model"] == "local-test-model"
    assert result["suggested_due_date"] is None
    assert "Verify the existing task" in result["action"]
    context = json.loads(requests[0]["messages"][0]["content"].split("CRM snapshot:\n", 1)[1])
    assert len(context["leads"]) == 1
    assert context["leads"][0]["id"] == lead["id"]
    assert "notes" not in context["leads"][0]
    assert context["pending_follow_ups"]
    assert "unknown or withdrawn" in requests[0]["messages"][-1]["content"]

    def unavailable(url, *, headers, json, timeout):
        return httpx.Response(429, request=httpx.Request("POST", url))

    monkeypatch.setattr(provider.httpx, "post", unavailable)
    fallback = client.post(path, json={"action": "next_action"}).json()
    assert fallback["mode"] == "Template"
    assert "rate-limited" in fallback["provider_notice"]


def test_chat_recovers_from_empty_provider_reply_and_labels_workspace_fallback(client, monkeypatch):
    import httpx
    from pharmalead import chat as provider

    monkeypatch.setenv("OPENROUTER_API_KEY", "local-chat-recovery-test")
    attempts = []

    def reply_on_retry(url, *, headers, json, timeout):
        attempts.append(json)
        body = {
            "model": "test/free",
            "choices": [{"message": {"content": "" if len(attempts) == 1 else "Meridian is stalled."}}],
        }
        return httpx.Response(200, request=httpx.Request("POST", url), json=body)

    monkeypatch.setattr(provider.httpx, "post", reply_on_retry)
    data = {"messages": [{"role": "user", "content": "Which opportunities are stalled?"}]}
    reply = client.post("/api/v1/chat", json=data)
    assert reply.json() == {"reply": "Meridian is stalled.", "model": "test/free"}
    assert len(attempts) == 2

    def rate_limited(url, *, headers, json, timeout):
        return httpx.Response(200, request=httpx.Request("POST", url), json={"error": {"code": 429}})

    monkeypatch.setattr(provider.httpx, "post", rate_limited)
    fallback = client.post("/api/v1/chat", json=data).json()
    assert fallback["source"] == "workspace"
    assert fallback["model"] is None
    assert "Meridian Multispecialty" in fallback["reply"]
    assert "rate-limited" in fallback["provider_notice"]
    unknown = {"messages": [{"role": "user", "content": "How does the model handle uncertainty?"}]}
    assert client.post("/api/v1/chat", json=unknown).status_code == 429


def test_coverage_preview_routes_in_priority_order_without_persisting(client):
    reps = {rep["id"]: rep for rep in client.get("/api/v1/reps").json()}
    assert client.post("/api/v1/reps/2", json={"available": True, "capacity": reps[2]["load"] + 1}).status_code == 200
    before_reps = client.get("/api/v1/reps").json()
    before_leads = client.get("/api/v1/leads").json()
    before_alerts = client.get("/api/v1/alerts").json()
    originals = {lead["organization"]: lead for lead in before_leads}
    endpoint = "/api/v1/routing/preview"
    scenario = {"rep_id": 1, "available": False, "capacity": 4, "include_assigned": True}

    output = client.post(endpoint, json=scenario).json()
    assert output["representative"] == "Ananya Rao"
    assert output["released"] == 2
    rows = {row["organization"]: row for row in output["rows"]}
    assert rows["Kestrel Care Hospital"]["before"] == "Ananya Rao"
    assert rows["Kestrel Care Hospital"]["after"] == "Vikram Patel"
    assert rows["Meridian Multispecialty"]["after"] is None
    assert "At capacity" in rows["Meridian Multispecialty"]["reason"]
    assert rows["Meridian Multispecialty"]["value"] == originals["Meridian Multispecialty"]["value"]
    assert "Riverbend Hospital" not in rows

    reduced = client.post(endpoint, json={**scenario, "available": True, "capacity": 1}).json()
    assert reduced["released"] == 1
    assert "Kestrel Care Hospital" not in {row["organization"] for row in reduced["rows"]}
    assert next(row for row in reduced["rows"] if row["organization"] == "Meridian Multispecialty")["after"] == "Vikram Patel"
    queue_only = client.post(endpoint, json={**scenario, "include_assigned": False}).json()
    assert queue_only["released"] == 0
    assert all(row["before"] is None for row in queue_only["rows"])

    assert client.get("/api/v1/reps").json() == before_reps
    assert client.get("/api/v1/leads").json() == before_leads
    assert client.get("/api/v1/alerts").json() == before_alerts
    assert client.post("/api/v1/auth/login", json={"role": "rep", "password": "rep-demo"}).status_code == 200
    assert client.post(endpoint, json=scenario).status_code == 403


def test_two_rep_leave_challenge_assigns_backups_and_scopes_rep_demo(client):
    url = "/api/v1/routing/leave-challenge"
    assert client.post(url, json={"rep_ids": [1, 1]}).status_code == 422
    response = client.post(url, json={"rep_ids": [1, 3]})
    assert response.status_code == 200
    result = response.json()
    assert result["on_leave"] == ["Ananya Rao", "Dr. Meera Nair"]
    rows = {row["organization"]: row for row in result["rows"]}
    assert rows["Kestrel Care Hospital"]["after"] == "Vikram Patel"
    assert rows["Meridian Multispecialty"]["after"] == "Vikram Patel"
    mumbai = rows["Northcrest Heart Centre"]
    assert mumbai["after"] == "Nina D'Souza"
    assert [row["score"] for row in result["rows"]] == sorted((row["score"] for row in result["rows"]), reverse=True)
    assert client.post(url, json={"rep_ids": [1, 3]}).status_code == 409

    reps = {rep["id"]: rep for rep in client.get("/api/v1/reps").json()}
    assert not reps[1]["available"] and not reps[3]["available"]
    leads = {lead["organization"]: lead for lead in client.get("/api/v1/leads").json()}
    assert leads["Riverbend Hospital"]["owner"] == "Ananya Rao"
    assert "Leave coverage" in next(
        item["detail"] for item in client.get(f'/api/v1/leads/{mumbai["id"]}').json()["timeline"]
        if item["kind"] == "Assigned"
    )

    assert client.post("/api/v1/auth/login", json={"role": "rep", "password": "rep-demo", "rep_id": 5}).status_code == 200
    identity = client.get("/api/v1/auth/me").json()
    assert identity == {"role": "rep", "name": "Nina D'Souza", "rep_id": 5}
    assert [lead["id"] for lead in client.get("/api/v1/leads").json()] == [mumbai["id"]]
    assert client.get(f'/api/v1/leads/{rows["Kestrel Care Hospital"]["id"]}').status_code == 404
    assert any(alert["lead_id"] == mumbai["id"] and alert["type"] == "assigned"
               for alert in client.get("/api/v1/alerts").json())
    assert client.post(url, json={"rep_ids": [2, 5]}).status_code == 403


def test_leave_challenge_keeps_uncovered_high_priority_open(client):
    response = client.post("/api/v1/routing/leave-challenge", json={"rep_ids": [1, 2]})
    assert response.status_code == 200
    result = response.json()
    assert result["other_released"] == 1
    assert result["rows"]
    assert all(row["after"] is None for row in result["rows"])
    assert any("Unavailable" in row["reason"] for row in result["rows"])
    intake(client, "Seaside Pediatrics", city="Mumbai", product="General portfolio", intent="Newsletter")
    high = next(row for row in client.get("/api/v1/leads").json() if row["organization"] == "Kestrel Care Hospital")
    assert high["status"] == "Unassigned"
    assert high["owner"] is None


def test_external_capture_and_additional_territory_routing(client, monkeypatch):
    endpoint = "/api/v1/intake/webhook"
    monkeypatch.setenv("LEAD_INGESTION_TOKEN", "local-test-token")
    data = {
        "external_id": "fictional-company-48", "source": "Landing page",
        "organization": "Westfield Oncology Centre", "city": "Hubballi",
        "segment": "Hospital", "product": "Oncology diagnostics",
        "intent": "Quote request", "engagement": 5, "value": 900000,
    }
    assert client.post(endpoint, json=data).status_code == 401
    reps = client.get("/api/v1/reps").json()
    oncology = next(rep for rep in reps if rep["specialty"] == data["product"] and rep["city"] == "Bengaluru")
    settings = {"available": True, "capacity": 20, "coverage_cities": ["Hubballi"]}
    assert client.post(f'/api/v1/reps/{oncology["id"]}', json=settings).status_code == 200

    headers = {"Authorization": "Bearer local-test-token"}
    response = client.post(endpoint, json=data, headers=headers)
    assert response.status_code == 201
    lead_id = response.json()["id"]
    assert client.post(endpoint, json=data, headers=headers).json()["id"] == lead_id
    lead = client.get(f"/api/v1/leads/{lead_id}").json()
    assert lead["source"] == "Landing page"
    assert lead["rep_id"] == oncology["id"]
    assert next(rep for rep in lead["candidates"] if rep["id"] == oncology["id"])["territory_fit"] == "Additional coverage"


def test_enrichment_interaction_risk_and_consent_aware_follow_up(client):
    content = ("Organization: Clearbrook Oncology Institute\nHospital in Bengaluru\nDepartment: Procurement\n"
               "Specialty: Oncology\nOncology diagnostics Demo request\nBusiness need: Demonstration for two sites")
    extracted = client.post("/api/v1/import/extracted-text", json={"text": content}).json()["fields"]
    assert extracted["department"] == "Procurement"
    assert extracted["specialty"] == "Oncology"
    assert extracted["business_need"] == "Demonstration for two sites"
    assert extracted["city"] == "Bengaluru"
    lead = intake(client, "Clearbrook Oncology Institute", department=extracted["department"],
                  specialty=extracted["specialty"], business_need=extracted["business_need"],
                  engagement=2, consent="Withdrawn").json()
    path = f'/api/v1/leads/{lead["id"]}'
    assert lead["status"] == "Assigned"
    response = client.post(path+"/interactions",json={"channel":"Webinar","outcome":"Asked for a product demo"})
    assert response.json()["score"] > lead["score"]
    assert client.get(path).json()["interactions"][0]["channel"] == "Webinar"
    assert client.post(path+"/tasks", json={"title":"Internal review","due":"2020-01-01"}).status_code == 200
    follow_up = client.post(path+"/copilot", json={"action":"next_action"}).json()["follow_up"]
    assert follow_up["channel"] == "Internal review"
    detail = client.get(path).json()
    assert "Overdue follow-up" in detail["risk_reasons"]
    assert detail["business_need"] == extracted["business_need"]


def test_csv_enrichment_and_merge_preserves_interaction_history(client):
    content = ('organization,source,notes\n'
               'Fictional Alder Clinic,Exhibition,"Bengaluru Clinic, Diagnostics, Demo request\n'
               'Department: Lab operations\nBusiness need: Compare diagnostics solutions"\n')
    preview = client.post("/api/v1/import/csv?preview=true", files={"file":("notes.csv", content)}).json()
    assert preview["sample"][0]["product"] == "Diagnostics"
    lead_id = client.post("/api/v1/import/csv", files={"file":("notes.csv", content)}).json()["ids"][0]
    assert client.get(f"/api/v1/leads/{lead_id}").json()["department"] == "Lab operations"
    duplicate = intake(client, "Fictional Alder Clinic", city="Bengaluru", product="Diagnostics", source="CRM").json()
    path = f'/api/v1/leads/{duplicate["id"]}'
    assert duplicate["duplicate_id"] == lead_id
    assert client.post(path+"/interactions", json={"channel":"CRM","outcome":"Prior commercial interaction logged"}).status_code == 200
    assert client.post(path+"/review",json={"decision":"merge"}).json()["id"] == lead_id
    canonical = client.get(f"/api/v1/leads/{lead_id}").json()
    assert canonical["merged_sources"] == ["Exhibition", "CRM"]
    assert canonical["interactions"][0]["channel"] == "CRM"
