from src.core.dependencies import get_current_user
from src.main import app
from src.models import Team, UserRole
from tests.test_ticket_copilot import _setup_org_and_agent, _setup_ticket


def test_bulk_assignment_preserves_omitted_fields_and_requires_explicit_update(client, db_session):
    org, actor = _setup_org_and_agent(db_session, "Bulk", "bulk-safe@example.com")
    actor.role = UserRole.OWNER
    team = Team(organization_id=org.id, name="Existing team")
    db_session.add(team)
    db_session.commit()
    ticket = _setup_ticket(db_session, org, actor)
    ticket.assigned_team_id = team.id
    db_session.commit()
    app.dependency_overrides[get_current_user] = lambda: actor
    path = "/api/v1/tickets/bulk/assign"
    body = {"ticket_ids": [str(ticket.id)]}
    invalid = client.post(path, json={**body, "sensitive": "synthetic-private-marker"})
    assert invalid.status_code == 422
    assert "synthetic-private-marker" not in invalid.text
    assert all(
        "input" not in error and "ctx" not in error
        for error in invalid.json()["error"]["details"]["errors"]
    )
    response = client.post(path, json={**body, "assigned_user_id": str(actor.id)})
    assert response.status_code == 200 and response.json()["results"][0]["success"]
    db_session.refresh(ticket)
    assert ticket.assigned_team_id == team.id
    assert ticket.assigned_user_id == actor.id
    response = client.post(path, json={**body, "assigned_team_id": None})
    assert response.json()["results"][0]["success"]
    db_session.refresh(ticket)
    assert ticket.assigned_team_id is None
    assert ticket.assigned_user_id == actor.id


def test_bulk_assignment_reports_foreign_ticket_without_changing_it(client, db_session):
    org, actor = _setup_org_and_agent(db_session, "Bulk", "bulk-owner@example.com")
    other_org, foreign = _setup_org_and_agent(db_session, "Foreign", "bulk-foreign@example.com")
    actor.role = UserRole.OWNER
    local = _setup_ticket(db_session, org, actor)
    remote = _setup_ticket(db_session, other_org, foreign)
    app.dependency_overrides[get_current_user] = lambda: actor
    response = client.post(
        "/api/v1/tickets/bulk/assign",
        json={"ticket_ids": [str(local.id), str(remote.id)], "assigned_user_id": str(actor.id)},
    )
    assert response.status_code == 200
    assert [item["success"] for item in response.json()["results"]] == [True, False]
    db_session.refresh(remote)
    assert remote.assigned_user_id == foreign.id
    response = client.post(
        "/api/v1/tickets/bulk/assign",
        json={"ticket_ids": [str(local.id)], "assigned_user_id": str(foreign.id)},
    )
    assert response.json()["results"][0]["success"] is False
    db_session.refresh(local)
    assert local.assigned_user_id == actor.id


def test_team_picker_is_scoped_and_customer_cannot_bulk_edit(client, db_session):
    org, actor = _setup_org_and_agent(db_session, "Bulk", "bulk-picker@example.com")
    other, _ = _setup_org_and_agent(db_session, "Foreign", "bulk-other-picker@example.com")
    local = Team(organization_id=org.id, name="Local")
    db_session.add_all([local, Team(organization_id=other.id, name="Foreign")])
    db_session.commit()
    app.dependency_overrides[get_current_user] = lambda: actor
    response = client.get("/api/v1/tickets/assignment-teams")
    assert response.status_code == 200
    assert response.json() == [{"id": str(local.id), "name": "Local"}]
    actor.role = UserRole.CUSTOMER
    db_session.commit()
    assert client.get("/api/v1/tickets/assignment-teams").status_code == 403
    assert (
        client.post(
            "/api/v1/tickets/bulk/assign",
            json={"ticket_ids": [str(local.id)], "assigned_user_id": None},
        ).status_code
        == 403
    )


def test_ticket_response_hides_legacy_cross_tenant_relationships(client, db_session):
    org, actor = _setup_org_and_agent(db_session, "Local", "local-relation@example.com")
    other, foreign = _setup_org_and_agent(db_session, "Foreign", "foreign-relation@example.com")
    actor.role = UserRole.OWNER
    local = _setup_ticket(db_session, org, actor)
    remote = _setup_ticket(db_session, other, foreign)
    local.customer_id = remote.customer_id
    local.assigned_user_id = foreign.id
    db_session.commit()
    app.dependency_overrides[get_current_user] = lambda: actor
    response = client.get(f"/api/v1/tickets/{local.id}")
    assert response.status_code == 200
    assert response.json()["customer"] is None
    assert response.json()["assigned_user"] is None


def test_routing_history_filter_validates_ticket_tenant_and_limits(client, db_session):
    org, actor = _setup_org_and_agent(db_session, "Local", "routing-filter@example.com")
    other, foreign = _setup_org_and_agent(
        db_session, "Foreign", "foreign-routing-filter@example.com"
    )
    actor.role = UserRole.OWNER
    ticket = _setup_ticket(db_session, other, foreign)
    db_session.commit()
    app.dependency_overrides[get_current_user] = lambda: actor
    assert client.get(f"/api/v1/routing/decisions?ticket_id={ticket.id}").status_code == 404
    assert client.get("/api/v1/routing/decisions?limit=101").status_code == 422
