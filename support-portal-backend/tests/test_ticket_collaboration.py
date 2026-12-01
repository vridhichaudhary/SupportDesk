from src.core.dependencies import get_current_user
from src.main import app
from src.models import Ticket, TicketMention, TicketThread, UserRole
from tests.test_ticket_copilot import _setup_org_and_agent, _setup_ticket


def test_saved_views_are_personal_and_validate_filters(client, db_session):
    _, actor = _setup_org_and_agent(db_session, "Views", "views@example.com")
    _, other = _setup_org_and_agent(db_session, "Other", "other-view@example.com")
    app.dependency_overrides[get_current_user] = lambda: actor
    response = client.post(
        "/api/v1/tickets/saved-filters", json={"name": "My queue", "filters": {"mine": True}}
    )
    assert response.status_code == 201
    view = response.json()
    assert (
        client.post(
            "/api/v1/tickets/saved-filters", json={"name": "Bad", "filters": {"unknown": True}}
        ).status_code
        == 422
    )
    app.dependency_overrides[get_current_user] = lambda: other
    assert client.get("/api/v1/tickets/saved-filters").json() == []
    assert client.delete("/api/v1/tickets/saved-filters/" + view["id"]).status_code == 404


def test_links_are_idempotent_and_tenant_scoped(client, db_session):
    org, actor = _setup_org_and_agent(db_session, "Links", "links@example.com")
    other_org, other = _setup_org_and_agent(db_session, "Other", "other-link@example.com")
    first = _setup_ticket(db_session, org, actor)
    second = Ticket(
        organization_id=org.id,
        customer_id=first.customer_id,
        ticket_number="SECOND",
        subject=first.subject,
        body="Another request",
    )
    db_session.add(second)
    db_session.commit()
    foreign = _setup_ticket(db_session, other_org, other)
    app.dependency_overrides[get_current_user] = lambda: actor
    path = f"/api/v1/tickets/{first.id}/links"
    response = client.post(path, json={"target_ticket_id": str(second.id)})
    assert response.status_code == 200
    reverse = client.post(
        f"/api/v1/tickets/{second.id}/links", json={"target_ticket_id": str(first.id)}
    )
    assert response.json()["id"] == reverse.json()["id"]
    assert len(client.get(path).json()) == 1
    assert client.post(path, json={"target_ticket_id": str(foreign.id)}).status_code == 404
    assert client.post(path, json={"target_ticket_id": str(first.id)}).status_code == 422


def test_mentions_validate_targets_and_stay_internal(client, db_session):
    org, actor = _setup_org_and_agent(db_session, "Mentions", "mention@example.com")
    _, foreign = _setup_org_and_agent(db_session, "Other", "foreign-mention@example.com")
    ticket = _setup_ticket(db_session, org, actor)
    app.dependency_overrides[get_current_user] = lambda: actor
    path = f"/api/v1/tickets/{ticket.id}/mention-note"
    assert (
        client.post(path, json={"body": "Private note", "user_ids": [str(foreign.id)]}).status_code
        == 422
    )
    assert db_session.query(TicketMention).count() == 0
    response = client.post(
        path, json={"body": "Private note", "user_ids": [str(actor.id), str(actor.id)]}
    )
    assert response.status_code == 201
    assert db_session.query(TicketMention).count() == 1
    thread = db_session.query(TicketThread).filter(TicketThread.body == "Private note").one()
    assert thread.thread_type.value == "INTERNAL_NOTE"
    assert len(client.get("/api/v1/tickets/mentions").json()) == 1
    actor.role = UserRole.CUSTOMER
    db_session.commit()
    assert client.get("/api/v1/tickets/mentions").status_code == 403


def test_collaborator_picker_excludes_other_tenants_and_customers(client, db_session):
    _, actor = _setup_org_and_agent(db_session, "Staff", "picker@example.com")
    _, foreign = _setup_org_and_agent(db_session, "Foreign", "foreign-picker@example.com")
    app.dependency_overrides[get_current_user] = lambda: actor
    response = client.get("/api/v1/tickets/collaborators")
    assert response.status_code == 200
    assert {item["id"] for item in response.json()} == {str(actor.id)}
    assert all(set(item) == {"id", "name"} for item in response.json())
    actor.role = UserRole.CUSTOMER
    db_session.commit()
    assert client.get("/api/v1/tickets/collaborators").status_code == 403
