"""Employee workspace login helpers + team/consult API tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app


def test_employee_workspace_consult_and_team():
    with TestClient(app) as client:
        joiners = client.get("/api/joiners").json()
        intern = next(j for j in joiners if j["role_type"] == "INTERN")
        fte = next(j for j in joiners if j["role_type"] == "FTE")

        ws = client.get(f"/api/employee/{intern['id']}/workspace")
        assert ws.status_code == 200
        body = ws.json()
        assert body["synthetic"] is True
        assert body["role_type"] == "INTERN"
        assert body["department"] == intern["department"]
        assert len(body["consult"]) >= 4
        roles = {c["role_label"] for c in body["consult"]}
        assert any("Mentor" in r for r in roles)
        assert any("HR" in r for r in roles)
        assert any("IT" in r for r in roles)
        assert len(body["team"]) >= 1
        assert any(m["is_self"] for m in body["team"])
        assert any("Git" in q or "mentor" in q.lower() or "IRA" in q for q in body["suggested_questions"])

        # Seed-stable
        assert client.get(f"/api/employee/{intern['id']}/workspace").json() == body

        fte_ws = client.get(f"/api/employee/{fte['id']}/workspace").json()
        assert fte_ws["role_type"] == "FTE"
        assert any("buddy" in c["role_label"].lower() for c in fte_ws["consult"])
        assert any(
            "department" in q.lower() or "process" in q.lower() or "IRA" in q
            for q in fte_ws["suggested_questions"]
        )

        assert client.get("/api/employee/SYN-J-MISSING/workspace").status_code == 404


