"""Synthetic demo data for DevVault: two organizations with repositories, a history of
builds, releases and a dependency inventory. Everything is invented. Used by
`python -m app.cli seed-demo`."""

from __future__ import annotations

import random
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .core.security import hash_password
from .models import Activity, Build, Dependency, Membership, Release, Repository, User, Workspace

DOMAIN = "devvault.lab"

ORGS = [
    ("Acme Platform", "Build and release pipelines for Acme Corp.",
     [("priya.raman", "Priya Raman", "Platform Lead", "owner"),
      ("scanner-a", "Alex Morgan", "Engineer", "member"),
      ("marcus.webb", "Marcus Webb", "Release Manager", "manager"),
      ("elena.kovacs", "Elena Kovacs", "Engineer", "member"),
      ("owen.price", "Owen Price", "Auditor", "viewer")]),
    ("Northwind Labs", "Internal services at Northwind.",
     [("scanner-b", "Jordan Blake", "Head of Engineering", "owner"),
      ("amara.osei", "Amara Osei", "Release Manager", "manager"),
      ("lucas.ferreira", "Lucas Ferreira", "Engineer", "member")]),
]

# (name, description, default_branch, visibility, [npm deps])
REPOS = [
    ("web-console", "Customer-facing web console.", "main", "private",
     [("react", "19.0.0"), ("next", "16.0.1"), ("word-wrap", "1.2.3")]),
    ("billing-api", "Billing and invoicing service.", "main", "private",
     [("fastify", "4.26.0"), ("pg", "8.11.3")]),
    ("mobile-app", "iOS and Android client.", "release", "internal",
     [("expo", "50.0.0"), ("zod", "3.22.4")]),
]
BRANCHES = ["main", "develop", "feature/search", "fix/login"]
STATUSES = ["success", "success", "success", "failed", "running"]


def _sha(rnd: random.Random) -> str:
    return "".join(rnd.choice("0123456789abcdef") for _ in range(40))


def seed_demo(s: Session, upload_dir=None, seed: int = 2026) -> dict[str, str]:
    if s.scalar(select(Workspace.id).limit(1)) is not None:
        raise RuntimeError("database already has organizations; reset it first")
    rnd = random.Random(seed)
    now = datetime.now(timezone.utc)
    passwords: dict[str, str] = {}

    def user(local, name, title, admin=False):
        pw = "Lab-" + secrets.token_urlsafe(18)
        u = User(email=f"{local}@{DOMAIN}", display_name=name, job_title=title,
                 password_hash=hash_password(pw), is_platform_admin=admin)
        s.add(u)
        s.flush()
        passwords[u.email] = pw
        return u

    user("platform-admin", "Platform Administrator", "IT", admin=True)
    for name, desc, people in ORGS:
        ws = Workspace(name=name, description=desc)
        s.add(ws)
        s.flush()
        contributors = []
        for local, pname, title, role in people:
            u = user(local, pname, title)
            s.add(Membership(workspace_id=ws.id, user_id=u.id, role=role))
            if role in ("member", "manager", "owner"):
                contributors.append(u)

        for rname, rdesc, branch, vis, deps in REPOS:
            repo = Repository(workspace_id=ws.id, name=rname, description=rdesc, default_branch=branch,
                              visibility=vis, created_by=contributors[0].id,
                              created_at=now - timedelta(days=rnd.randint(120, 400)))
            s.add(repo)
            s.flush()
            for dname, dver in deps:
                s.add(Dependency(workspace_id=ws.id, repository_id=repo.id, ecosystem="npm", name=dname, version=dver))

            number = 0
            last_success = None
            for _ in range(rnd.randint(6, 12)):
                number += 1
                status = rnd.choice(STATUSES)
                at = now - timedelta(days=rnd.uniform(0, 90), minutes=rnd.randint(0, 59))
                b = Build(workspace_id=ws.id, repository_id=repo.id, number=number, commit_sha=_sha(rnd),
                          branch=rnd.choice(BRANCHES), status=status, triggered_by=rnd.choice(contributors).id,
                          created_at=at, finished_at=(at + timedelta(minutes=rnd.randint(2, 20))) if status in ("success", "failed") else None)
                s.add(b)
                s.flush()
                if status == "success":
                    last_success = b
            if last_success is not None:
                for i in range(rnd.randint(1, 3)):
                    s.add(Release(workspace_id=ws.id, repository_id=repo.id, version=f"1.{i}.0",
                                  notes=f"Release 1.{i}.0 of {rname}.", build_id=last_success.id,
                                  created_by=contributors[0].id, created_at=now - timedelta(days=rnd.randint(0, 60))))
            s.add(Activity(workspace_id=ws.id, actor_id=contributors[0].id, verb="created", object_type="repository",
                           object_id=repo.id, summary=f"created repository {rname}", at=repo.created_at))
    s.commit()
    return passwords
