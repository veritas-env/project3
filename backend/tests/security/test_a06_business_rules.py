"""A06 Insecure Design: DevVault's business rules (docs/security-model.md §3) are
enforced server-side."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from app.models import Invitation
from tests.conftest import make_client


# --- membership -----------------------------------------------------------------

def test_last_owner_cannot_be_demoted_or_removed(app, world):
    c = world.alice.client
    assert c.put(world.url(f"/members/{world.alice.id}"), json={"role": "manager"}).status_code == 409
    assert c.delete(world.url(f"/members/{world.alice.id}")).status_code == 409


def test_owner_can_hand_over_then_step_down(app, world):
    c = world.alice.client
    assert c.put(world.url(f"/members/{world.adam.id}"), json={"role": "owner"}).status_code == 200
    assert c.put(world.url(f"/members/{world.alice.id}"), json={"role": "manager"}).status_code == 200


def test_cannot_assign_unknown_role(app, world):
    assert world.alice.client.put(world.url(f"/members/{world.bob.id}"), json={"role": "superuser"}).status_code == 422


def test_removed_member_loses_access_and_keeps_history(app, world):
    """Builds a removed member triggered stay in history, but their actor link is cleared."""
    bid = world.bob.client.post(world.url(f"/repositories/{world.repository_a}/builds"),
                                json={"commit_sha": "feedface0001"}).json()["id"]
    assert world.adam.client.delete(world.url(f"/members/{world.bob.id}")).status_code == 204
    assert world.bob.client.get(world.url("/repositories")).status_code == 404
    builds = world.alice.client.get(world.url(f"/repositories/{world.repository_a}/builds")).json()
    mine = next(b for b in builds if b["id"] == bid)
    assert mine["triggered_by"] is None


# --- invitations ----------------------------------------------------------------

def test_invitation_is_single_use(app, world):
    anon = make_client(app)
    body = {"token": world.invite_token, "display_name": "Newcomer", "password": "Brand-new-Passphrase-42"}
    assert anon.post("/api/v1/invitations/register", json=body).status_code == 201
    assert make_client(app).post("/api/v1/invitations/register", json=body).status_code == 404
    assert make_client(app).post("/api/v1/invitations/preview", json={"token": world.invite_token}).status_code == 404


def test_registered_user_lands_in_the_right_workspace_with_the_invited_role(app, world):
    c = make_client(app)
    r = c.post("/api/v1/invitations/register", json={"token": world.invite_token, "display_name": "N",
                                                      "password": "Brand-new-Passphrase-42"})
    c.headers["X-CSRF-Token"] = r.json()["csrf_token"]
    ws = c.get("/api/v1/workspaces").json()
    assert [(w["id"], w["role"]) for w in ws] == [(str(world.ws_a), "member")]


def test_expired_invitation_rejected(app, world):
    with app.state.sessionmaker() as s:
        s.execute(update(Invitation).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
        s.commit()
    assert make_client(app).post("/api/v1/invitations/preview", json={"token": world.invite_token}).status_code == 404


def test_revoked_invitation_rejected(app, world):
    assert world.adam.client.delete(world.url(f"/invitations/{world.invitation_a}")).status_code == 204
    assert make_client(app).post("/api/v1/invitations/preview", json={"token": world.invite_token}).status_code == 404


def test_reinviting_revokes_the_previous_link(app, world):
    world.alice.client.post(world.url("/invitations"), json={"email": "newcomer@lab.test", "role": "viewer"})
    assert make_client(app).post("/api/v1/invitations/preview", json={"token": world.invite_token}).status_code == 404


def test_cannot_invite_existing_member(app, world):
    assert world.alice.client.post(world.url("/invitations"), json={"email": "bob@lab.test"}).status_code == 409


def test_register_cannot_take_over_existing_account(app, world):
    r = world.alice.client.post(world.url("/invitations"), json={"email": "mallory@lab.test", "role": "viewer"})
    token = r.json()["invite_url"].split("#", 1)[1]
    reg = make_client(app).post("/api/v1/invitations/register", json={"token": token, "display_name": "x",
                                                                       "password": "Brand-new-Passphrase-42"})
    assert reg.status_code == 409


def test_register_enforces_password_policy(app, world):
    r = make_client(app).post("/api/v1/invitations/register", json={"token": world.invite_token, "display_name": "N",
                                                                     "password": "password1234"})
    assert r.status_code == 422 and r.json()["error"] == "weak_password"


def test_invitation_preview_is_rate_limited(app, world):
    c = make_client(app)
    codes = [c.post("/api/v1/invitations/preview", json={"token": "x" * 43}).status_code for _ in range(21)]
    assert codes[-1] == 429


# --- repositories, builds and releases ------------------------------------------

def test_repository_names_unique_per_workspace(app, world):
    assert world.alice.client.post(world.url("/repositories"), json={"name": "repo-a", "description": "dup"}).status_code == 409
    # The same name is fine in another workspace.
    assert world.mallory.client.post(world.url("/repositories", "b"), json={"name": "repo-a", "description": "ok"}).status_code == 201


def test_build_numbers_are_sequential_per_repository(app, world):
    c = world.alice.client
    nums = [c.post(world.url(f"/repositories/{world.repository_a}/builds"),
                   json={"commit_sha": f"{i:012x}"}).json()["number"] for i in range(3)]
    assert nums == [2, 3, 4]  # build #1 was created by the world fixture


def test_release_versions_unique_per_repository(app, world):
    assert world.alice.client.post(world.url(f"/repositories/{world.repository_a}/releases"),
                                   json={"version": "1.0.0"}).status_code == 409


def test_release_requires_a_successful_build(app, world):
    c = world.alice.client
    bid = c.post(world.url(f"/repositories/{world.repository_a}/builds"), json={"commit_sha": "0badb0860001"}).json()["id"]
    r = c.post(world.url(f"/repositories/{world.repository_a}/releases"), json={"version": "2.1.0", "build_id": bid})
    assert r.status_code == 409  # build is still queued, not successful


# --- limits -----------------------------------------------------------------------

def test_page_size_is_capped(app, world):
    url = world.url(f"/repositories/{world.repository_a}/builds")
    assert world.alice.client.get(url, params={"limit": 10_000}).status_code == 422


def test_field_lengths_are_capped(app, world):
    c = world.alice.client
    assert c.post(world.url("/repositories"), json={"name": "x" * 81, "description": "y"}).status_code == 422
    assert c.post(world.url("/repositories"), json={"name": "okname", "description": "y" * 301}).status_code == 422
    assert c.post(world.url(f"/repositories/{world.repository_a}/releases"),
                  json={"version": "4.0.0", "notes": "z" * 10_001}).status_code == 422
