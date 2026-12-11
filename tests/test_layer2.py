"""Layer 2 Employer Command Center API tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app


def _login(client: TestClient, username: str = "ops.admin", password: str = "ops-demo-2026") -> dict:
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["token"]
    return {"Authorization": f"Bearer {token}", "X-SmartStart-Token": token}


def test_employer_auth_gate_and_demo_accounts():
    with TestClient(app) as client:
        denied = client.get("/api/dashboard")
        assert denied.status_code == 401

        accounts = client.get("/api/auth/demo-accounts")
        assert accounts.status_code == 200
        body = accounts.json()
        assert body["synthetic"] is True
        usernames = {a["username"] for a in body["accounts"]}
        assert {"hr.jordan", "it.riley", "mgr.chen", "mgr.park", "mgr.singh", "mgr.cole", "ops.admin"} <= usernames

        bad = client.post("/api/auth/login", json={"username": "hr.jordan", "password": "wrong"})
        assert bad.status_code == 401

        headers = _login(client, "hr.jordan", "hr-demo-2026")
        me = client.get("/api/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["persona"] == "HR"


def test_layer2_dashboard_alerts_analytics_integrations():
    with TestClient(app) as client:
        headers = _login(client)
        dash = client.get("/api/dashboard", headers=headers)
        assert dash.status_code == 200
        body = dash.json()
        assert body["synthetic"] is True
        assert body["total_joiners"] == 30
        assert len(body["rows"]) == 30
        row = body["rows"][0]
        for key in (
            "id",
            "name",
            "email",
            "current_state",
            "days_in_pipeline",
            "docs_status",
            "hardware_status",
            "it_sla_breached",
            "manager_id",
            "manager_name",
            "synthetic",
        ):
            assert key in row
        assert row["email"].endswith("@synthetic.smartstart.example")
        assert row["id"].startswith("SYN-J-")
        assert row["manager_id"].startswith("MGR-")

        alerts = client.get("/api/alerts", headers=headers)
        assert alerts.status_code == 200
        alert_body = alerts.json()
        assert alert_body["synthetic"] is True
        assert alert_body["total"] >= 1
        assert all(a["synthetic"] for a in alert_body["alerts"])

        analytics = client.get("/api/analytics", headers=headers)
        assert analytics.status_code == 200
        a = analytics.json()
        assert a["synthetic"] is True
        assert a["avg_onboarding_days"] > 0
        assert a["bottleneck_counts"]
        assert len(a["onboarding_trend"]) >= 1
        assert a["cohort_size"] == 30
        assert a["role_view"] == "All"

        integrations = client.get("/api/integrations", headers=headers)
        assert integrations.status_code == 200
        integ = integrations.json()
        assert integ["synthetic"] is True
        systems = {i["system"] for i in integ["integrations"]}
        assert systems == {"iCIMS", "ServiceNow", "Jira"}


def test_hiring_managers_split_cohort():
    with TestClient(app) as client:
        joiners = client.get("/api/joiners").json()
        manager_ids = {j["manager_id"] for j in joiners}
        assert manager_ids == {"MGR-CHEN", "MGR-PARK", "MGR-SINGH", "MGR-COLE"}
        # No single manager owns the whole cohort
        counts = {mid: sum(1 for j in joiners if j["manager_id"] == mid) for mid in manager_ids}
        assert all(c >= 1 for c in counts.values())
        assert max(counts.values()) < 30

        # Each manager login only sees their team
        for username, password, mid in (
            ("mgr.chen", "mgr-chen-2026", "MGR-CHEN"),
            ("mgr.park", "mgr-park-2026", "MGR-PARK"),
            ("mgr.singh", "mgr-singh-2026", "MGR-SINGH"),
            ("mgr.cole", "mgr-cole-2026", "MGR-COLE"),
        ):
            headers = _login(client, username, password)
            dash = client.get("/api/dashboard", headers=headers).json()
            assert dash["total_joiners"] == counts[mid]
            assert all(r["manager_id"] == mid for r in dash["rows"])
            analytics = client.get("/api/analytics", headers=headers).json()
            assert analytics["cohort_size"] == counts[mid]




def test_assignable_owners_for_bottleneck():
    """Assign modal lists team owners scoped to the joiner's bottleneck queue."""
    with TestClient(app) as client:
        headers = _login(client, "ops.admin", "ops-demo-2026")
        dash = client.get("/api/dashboard", headers=headers).json()
        assert dash["rows"]
        target = next((r for r in dash["rows"] if r.get("bottleneck")), dash["rows"][0])
        res = client.get(f"/api/joiners/{target['id']}/owners", headers=headers)
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["joiner_id"] == target["id"]
        assert body["synthetic"] is True
        assert body["queue"] in {"HR", "IT", "Manager", "Ops"}
        assert len(body["owners"]) >= 2
        names = {o["name"] for o in body["owners"]}
        assert body["manager_name"] in names
        assert body["mentor_name"] in names
        denied = client.get(f"/api/joiners/{target['id']}/owners")
        assert denied.status_code == 401


