"""A08 Software or Data Integrity Failures: the server owns the fields it controls, and
clients can't set fields they shouldn't (mass assignment, CWE-915)."""

from __future__ import annotations

import pytest

from tests.conftest import make_client


def test_build_number_and_status_are_server_controlled(app, world):
    """The client cannot choose a build's number or start it as already successful."""
    r = world.bob.client.post(world.url(f"/repositories/{world.repository_a}/builds"),
                              json={"commit_sha": "a1b2c3d4e5f6"})
    assert r.status_code == 201
    assert r.json()["status"] == "queued"  # never trusts a client-supplied status
    assert r.json()["number"] >= 1


@pytest.mark.parametrize("extra", [
    {"workspace_id": "00000000-0000-0000-0000-000000000000"},
    {"repository_id": "00000000-0000-0000-0000-000000000000"},
    {"number": 1},
    {"status": "success"},
    {"triggered_by": "00000000-0000-0000-0000-000000000000"},
    {"id": "00000000-0000-0000-0000-000000000000"},
    {"created_at": "2000-01-01T00:00:00Z"},
    {"finished_at": "2000-01-01T00:00:00Z"},
])
def test_build_rejects_server_owned_fields(app, world, extra):
    r = world.bob.client.post(world.url(f"/repositories/{world.repository_a}/builds"),
                              json={"commit_sha": "a1b2c3d4e5f6", **extra})
    assert r.status_code == 422


@pytest.mark.parametrize("extra", [
    {"workspace_id": "00000000-0000-0000-0000-000000000000"},
    {"created_by": "00000000-0000-0000-0000-000000000000"},
    {"id": "00000000-0000-0000-0000-000000000000"},
    {"created_at": "2000-01-01T00:00:00Z"},
    {"build_count": 99},
])
def test_repository_rejects_server_owned_fields(app, world, extra):
    r = world.alice.client.post(world.url("/repositories"), json={"name": "serverowned", "description": "x", **extra})
    assert r.status_code == 422


@pytest.mark.parametrize("extra", [{"visibility": "public"}, {"name": "renamed"}, {"created_by": None}])
def test_repository_update_rejects_server_owned_or_invalid_fields(app, world, extra):
    assert world.alice.client.patch(world.url(f"/repositories/{world.repository_a}"), json=extra).status_code == 422


def test_release_rejects_server_owned_fields(app, world):
    r = world.alice.client.post(world.url(f"/repositories/{world.repository_a}/releases"),
                                json={"version": "8.0.0", "created_by": "00000000-0000-0000-0000-000000000000"})
    assert r.status_code == 422


def test_login_rejects_extra_fields(app, world):
    r = make_client(app).post("/api/v1/auth/login", json={"email": world.bob.email, "password": world.bob.password,
                                                          "is_platform_admin": True})
    assert r.status_code == 422


def test_invitation_role_and_email_come_from_the_invitation(app, world):
    r = make_client(app).post("/api/v1/invitations/register", json={
        "token": world.invite_token, "display_name": "N", "password": "Brand-new-Passphrase-42", "role": "owner"})
    assert r.status_code == 422


def test_role_body_cannot_smuggle_user(app, world):
    r = world.alice.client.put(world.url(f"/members/{world.bob.id}"), json={"role": "viewer", "user_id": str(world.vera.id)})
    assert r.status_code == 422
