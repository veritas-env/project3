"""A05 Injection: all queries are parameterised, path and query params are typed,
identifiers are format-checked, and payloads are stored as data and returned as JSON."""

from __future__ import annotations

import uuid

import pytest

SQLI = [
    "' OR '1'='1",
    "'; DROP TABLE repositories; --",
    "\\' OR 1=1 --",
    "%' AND pg_sleep(3) IS NULL AND '%'='",
    "' UNION SELECT email, password_hash FROM users --",
    "%",
    "_",
]


def repos_url(w):
    return w.url("/repositories")


@pytest.mark.parametrize("payload", SQLI)
def test_repository_name_payloads_are_inert(app, world, payload):
    """A SQLi-shaped repository name is either rejected by the format rule or stored
    verbatim as data — never executed."""
    r = world.alice.client.post(repos_url(world), json={"name": payload, "description": "x"})
    assert r.status_code in (201, 422)
    if r.status_code == 201:
        assert r.json()["name"] == payload
    # the table still exists and the original repo is still there
    assert world.alice.client.get(repos_url(world)).status_code == 200


@pytest.mark.parametrize("bad", ["Not Lowercase", "has space", "white'; drop", "x" * 81, ""])
def test_repository_name_format_enforced(app, world, bad):
    assert world.alice.client.post(repos_url(world), json={"name": bad, "description": "x"}).status_code == 422


@pytest.mark.parametrize("sha", ["zzz", "' OR 1=1", "a1b2c3", "x" * 41, "A1B2C3D4"])
def test_commit_sha_format_enforced(app, world, sha):
    r = world.alice.client.post(world.url(f"/repositories/{world.repository_a}/builds"), json={"commit_sha": sha})
    assert r.status_code == 422


@pytest.mark.parametrize("ver", ["1.0.0; DROP TABLE releases", "' OR '1'='1", "with space", "x" * 41])
def test_release_version_format_enforced(app, world, ver):
    r = world.alice.client.post(world.url(f"/repositories/{world.repository_a}/releases"), json={"version": ver})
    assert r.status_code == 422


def test_path_ids_must_be_uuids(app, world):
    c = world.alice.client
    assert c.get(world.url("/repositories/1%20OR%201=1")).status_code == 422
    r = c.post(world.url(f"/repositories/{world.repository_a}/builds/not-a-uuid/status"), json={"status": "success"})
    assert r.status_code == 422


def test_unknown_uuid_is_not_found(app, world):
    assert world.alice.client.get(world.url(f"/repositories/{uuid.uuid4()}")).status_code == 404


def test_limit_param_is_typed_and_bounded(app, world):
    c = world.alice.client
    url = world.url(f"/repositories/{world.repository_a}/builds")
    assert c.get(url, params={"limit": "10 OR 1=1"}).status_code == 422
    assert c.get(url, params={"limit": 10_000}).status_code == 422
    assert c.get(url, params={"limit": 50}).status_code == 200


def test_html_is_stored_as_data_and_returned_as_json(app, world):
    payload = "<script>alert(1)</script><img src=x onerror=alert(1)>"
    c = world.alice.client
    r = c.post(world.url(f"/repositories/{world.repository_a}/releases"),
               json={"version": "5.5.5", "notes": payload})
    assert r.status_code == 201 and r.headers["content-type"].startswith("application/json")
    assert r.json()["notes"] == payload


def test_validation_errors_do_not_reflect_input(app, world):
    marker = "<svg/onload=alert('reflected')>"
    r = world.alice.client.post(repos_url(world), json={"name": marker, "description": "x"})
    assert r.status_code == 422 and marker not in r.text and "onload" not in r.text


def test_ecosystem_filter_is_typed(app, world):
    r = world.alice.client.post(world.url(f"/repositories/{world.repository_a}/dependencies"),
                                json={"ecosystem": "npm' OR 1=1", "name": "x", "version": "1.0.0"})
    assert r.status_code == 422
