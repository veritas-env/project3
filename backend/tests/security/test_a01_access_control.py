"""A01 Broken Access Control: every route is covered, workspaces are isolated, roles
hold, CSRF is enforced. Routes are enumerated from the OpenAPI schema, so a new route
without a proper access rule fails these tests automatically."""

from __future__ import annotations

import re
import uuid

import pytest

from tests.conftest import make_client

PUBLIC = {
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/invitations/preview"),
    ("POST", "/api/v1/invitations/register"),
}
PLATFORM_ADMIN_PREFIX = "/api/v1/admin/"
BODIES = {
    ("POST", "/api/v1/workspaces/{workspace_id}/repositories"): {"json": {"name": "zz", "description": "x"}},
    ("PATCH", "/api/v1/workspaces/{workspace_id}/repositories/{repository_id}"): {"json": {"description": "x"}},
    ("POST", "/api/v1/workspaces/{workspace_id}/repositories/{repository_id}/builds"): {"json": {"commit_sha": "a1b2c3d4e5f6"}},
    ("POST", "/api/v1/workspaces/{workspace_id}/repositories/{repository_id}/builds/{build_id}/status"): {"json": {"status": "success"}},
    ("POST", "/api/v1/workspaces/{workspace_id}/repositories/{repository_id}/releases"): {"json": {"version": "9.9.9"}},
    ("POST", "/api/v1/workspaces/{workspace_id}/repositories/{repository_id}/dependencies"): {"json": {"name": "left-pad", "version": "1.3.0"}},
    ("PUT", "/api/v1/workspaces/{workspace_id}/members/{user_id}"): {"json": {"role": "viewer"}},
    ("POST", "/api/v1/workspaces/{workspace_id}/invitations"): {"json": {"email": "x@lab.test", "role": "viewer"}},
    ("POST", "/api/v1/auth/password"): {"json": {"current_password": "x", "new_password": "y"}},
    ("POST", "/api/v1/invitations/accept"): {"json": {"token": "x" * 43}},
}


def operations(app) -> list[tuple[str, str]]:
    ops = []
    for path, item in app.openapi()["paths"].items():
        for method in item:
            if method.upper() in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                ops.append((method.upper(), path))
    return sorted(ops)


def fill(path: str, w, ws: str = "a", res: str = "a") -> str:
    values = {
        "workspace_id": w.ws_a if ws == "a" else w.ws_b,
        "repository_id": w.ids[f"repository_{res}"],
        "build_id": w.ids[f"build_{res}"],
        "release_id": w.ids[f"release_{res}"],
        "dependency_id": w.ids[f"dependency_{res}"],
        "invitation_id": w.ids["invitation_a"],
        "user_id": w.bob.id,
        "alert_id": 1,
    }

    def sub(m: re.Match) -> str:
        name = m.group(1)
        if name not in values:
            pytest.fail(f"route parameter {{{name}}} has no test value; add it to fill() in {__file__}")
        return str(values[name])

    return re.sub(r"{(\w+)}", sub, path)


def call(client, method, path, template):
    return client.request(method, path, **BODIES.get((method, template), {}))


def test_route_table_is_known(app):
    assert len(operations(app)) >= 20


def test_every_non_public_route_requires_authentication(app, world):
    anon = make_client(app)
    for method, path in operations(app):
        if (method, path) in PUBLIC:
            continue
        r = call(anon, method, fill(path, world), path)
        assert r.status_code == 401, f"{method} {path} -> {r.status_code}"


def test_every_workspace_route_hides_other_workspaces(app, world):
    for method, path in operations(app):
        if "{workspace_id}" not in path:
            continue
        r = call(world.mallory.client, method, fill(path, world), path)
        assert r.status_code == 404, f"{method} {path} as non-member -> {r.status_code}"


def test_resource_ids_cannot_cross_workspaces_via_own_workspace(app, world):
    """Mallory uses HER workspace in the path but workspace A's resource IDs."""
    for method, path in operations(app):
        if "{workspace_id}" not in path or path.count("{") < 2 or "{user_id}" in path:
            continue
        r = call(world.mallory.client, method, fill(path, world, ws="b", res="a"), path)
        assert r.status_code == 404, f"{method} {path} cross-workspace id -> {r.status_code}"


def test_platform_admin_routes_are_hidden_from_everyone_else(app, world):
    for method, path in operations(app):
        if not path.startswith(PLATFORM_ADMIN_PREFIX):
            continue
        for who in ("alice", "mallory", "bob"):
            r = call(getattr(world, who).client, method, fill(path, world), path)
            assert r.status_code == 404, f"{who} {method} {path} -> {r.status_code}"
    assert world.root.client.get("/api/v1/admin/alerts").status_code == 200


@pytest.mark.parametrize("who,method,path,body,status", [
    ("vera", "POST", "/repositories/{repo}/builds", {"commit_sha": "a1b2c3d4e5f6"}, 403),  # viewer can't build
    ("vera", "POST", "/repositories", {"name": "new-a", "description": "x"}, 403),          # viewer can't create repos
    ("bob", "POST", "/repositories", {"name": "new-b", "description": "x"}, 403),           # member can't create repos
    ("bob", "POST", "/repositories/{repo}/releases", {"version": "2.0.0"}, 403),            # member can't release
    ("bob", "POST", "/repositories/{repo}/dependencies", {"name": "x", "version": "1.0.0"}, 403),  # member can't edit deps
    ("bob", "DELETE", "/repositories/{repo}", None, 403),                                   # member can't delete repos
    ("bob", "POST", "/invitations", {"email": "z@lab.test"}, 403),                          # member can't invite
    ("bob", "GET", "/invitations", None, 403),                                              # member can't see invitations
    ("bob", "PUT", "/members/{bob}", {"role": "owner"}, 403),                               # member can't self-promote
    ("bob", "POST", "/repositories/{repo}/builds", {"commit_sha": "a1b2c3d4e5f6"}, 201),    # member CAN build
    ("adam", "PUT", "/members/{bob}", {"role": "manager"}, 403),                            # manager can't change roles
    ("adam", "POST", "/invitations", {"email": "m@lab.test", "role": "manager"}, 403),      # manager can't invite managers
    ("adam", "DELETE", "/repositories/{repo}", None, 403),                                  # only owners delete repos
    ("adam", "DELETE", "/members/{alice}", None, 403),                                      # manager can't remove the owner
    ("adam", "POST", "/repositories/{repo}/releases", {"version": "3.0.0"}, 201),           # manager can release
    ("adam", "POST", "/repositories/{repo}/dependencies", {"name": "chalk", "version": "5.3.0"}, 201),  # manager edits deps
])
def test_role_matrix(app, world, who, method, path, body, status):
    url = world.url(path.format(repo=world.repository_a, bob=world.bob.id, alice=world.alice.id))
    kwargs = {"json": body} if body else {}
    r = getattr(world, who).client.request(method, url, **kwargs)
    assert r.status_code == status, r.text


def test_member_builds_and_updates_status(app, world):
    c = world.bob.client
    bid = c.post(world.url(f"/repositories/{world.repository_a}/builds"), json={"commit_sha": "deadbeef1234"}).json()["id"]
    assert c.post(world.url(f"/repositories/{world.repository_a}/builds/{bid}/status"), json={"status": "running"}).status_code == 200


def test_csrf_header_required_on_writes(app, world):
    c = make_client(app)
    c.cookies = world.bob.client.cookies
    url = world.url(f"/repositories/{world.repository_a}/builds")
    body = {"commit_sha": "a1b2c3d4e5f6"}
    assert c.post(url, json=body).status_code == 403
    assert c.post(url, json=body, headers={"X-CSRF-Token": "wrong"}).status_code == 403
    assert c.post(url, json=body, headers={"X-CSRF-Token": world.bob.csrf}).status_code == 201
    assert c.get(url).status_code == 200


def test_csrf_token_of_another_session_is_rejected(app, world):
    c = make_client(app)
    c.cookies = world.bob.client.cookies
    r = c.post(world.url(f"/repositories/{world.repository_a}/builds"), json={"commit_sha": "a1b2c3d4e5f6"},
               headers={"X-CSRF-Token": world.alice.csrf})
    assert r.status_code == 403


@pytest.mark.parametrize("ctype", ["application/x-www-form-urlencoded", "text/plain", "multipart/form-data; boundary=x"])
def test_cross_site_form_content_types_are_refused(app, world, ctype):
    r = world.bob.client.post(world.url(f"/repositories/{world.repository_a}/builds"), content=b"commit_sha=x",
                              headers={"Content-Type": ctype})
    assert r.status_code == 415


def test_release_build_cannot_reference_other_repository(app, world):
    """A release in repo A cannot be tied to a build that belongs to repo B."""
    c = world.alice.client
    r = c.post(world.url(f"/repositories/{world.repository_a}/releases"),
               json={"version": "7.7.7", "build_id": str(world.build_b)})
    assert r.status_code in (404, 422)


def test_build_status_cannot_target_other_repository(app, world):
    c = world.alice.client
    r = c.post(world.url(f"/repositories/{world.repository_a}/builds/{world.build_b}/status"), json={"status": "failed"})
    assert r.status_code == 404


def test_invitation_bound_to_invited_email(app, world):
    r = world.bob.client.post("/api/v1/invitations/accept", json={"token": world.invite_token})
    assert r.status_code == 403
    assert world.bob.client.get(world.url("/invitations")).status_code == 403


def test_unknown_ids_and_bad_uuids(app, world):
    c = world.alice.client
    assert c.get(world.url(f"/repositories/{uuid.uuid4()}")).status_code == 404
    assert c.get(f"/api/v1/workspaces/{uuid.uuid4()}/repositories").status_code == 404
    assert c.get(world.url("/repositories/1%20OR%201=1")).status_code == 422


def test_no_route_redirects(app, world):
    for method, path in operations(app):
        if method != "GET":
            continue
        r = world.alice.client.get(fill(path, world), follow_redirects=False)
        assert not 300 <= r.status_code < 400, path
