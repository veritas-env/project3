"""Repositories and their builds, releases and dependency inventory.

Everything here is scoped to a workspace (an organization). A repository is read by any
member (viewer+), builds are triggered by contributors (member+), and repository settings,
releases and the dependency inventory are managed by maintainers (manager+)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..core.db import get_db
from ..models import Activity, Build, Dependency, Release, Repository, User
from ..schemas import (
    ActivityOut,
    BuildIn,
    BuildOut,
    BuildStatusIn,
    DashboardOut,
    DependencyIn,
    DependencyOut,
    ReleaseIn,
    ReleaseOut,
    RepositoryIn,
    RepositoryOut,
    RepositoryUpdate,
)
from ..services import activity
from .common import load
from .deps import WorkspaceContext, workspace_access

router = APIRouter(prefix="/api/v1/workspaces/{workspace_id}", tags=["devops"])

TERMINAL = {"success", "failed"}


# --- serializers ----------------------------------------------------------------

def repo_out(db: Session, r: Repository) -> RepositoryOut:
    builds = db.scalar(select(func.count()).select_from(Build).where(Build.repository_id == r.id))
    releases = db.scalar(select(func.count()).select_from(Release).where(Release.repository_id == r.id))
    return RepositoryOut(id=r.id, name=r.name, description=r.description, default_branch=r.default_branch,
                         visibility=r.visibility, created_by=r.created_by, created_at=r.created_at,
                         build_count=builds, release_count=releases)


def build_out(b: Build) -> BuildOut:
    return BuildOut(id=b.id, repository_id=b.repository_id, number=b.number, commit_sha=b.commit_sha,
                    branch=b.branch, status=b.status, triggered_by=b.triggered_by,
                    created_at=b.created_at, finished_at=b.finished_at)


def release_out(r: Release) -> ReleaseOut:
    return ReleaseOut(id=r.id, repository_id=r.repository_id, version=r.version, notes=r.notes,
                      build_id=r.build_id, created_by=r.created_by, created_at=r.created_at)


def dep_out(d: Dependency) -> DependencyOut:
    return DependencyOut(id=d.id, repository_id=d.repository_id, ecosystem=d.ecosystem,
                         name=d.name, version=d.version, created_at=d.created_at)


def activity_out(db: Session, a: Activity) -> ActivityOut:
    actor = db.get(User, a.actor_id) if a.actor_id else None
    return ActivityOut(id=a.id, at=a.at, actor_id=a.actor_id, actor_name=actor.display_name if actor else None,
                       verb=a.verb, object_type=a.object_type, object_id=a.object_id, summary=a.summary,
                       link=activity.link_for(a.workspace_id, a.object_type, a.object_id))


# --- repositories ---------------------------------------------------------------

@router.get("/repositories", response_model=list[RepositoryOut])
def list_repositories(ctx: WorkspaceContext = Depends(workspace_access("viewer")), db: Session = Depends(get_db)) -> list[RepositoryOut]:
    rows = db.scalars(select(Repository).where(Repository.workspace_id == ctx.workspace.id).order_by(Repository.name))
    return [repo_out(db, r) for r in rows]


@router.post("/repositories", response_model=RepositoryOut, status_code=201)
def create_repository(body: RepositoryIn, ctx: WorkspaceContext = Depends(workspace_access("manager")), db: Session = Depends(get_db)) -> RepositoryOut:
    if db.scalar(select(Repository).where(Repository.workspace_id == ctx.workspace.id, Repository.name == body.name)):
        raise HTTPException(409, "repository_exists")
    r = Repository(workspace_id=ctx.workspace.id, created_by=ctx.user.id, **body.model_dump())
    db.add(r)
    db.flush()
    activity.log(db, ctx.workspace.id, ctx.user.id, "created", "repository", r.id, f"created repository {r.name}")
    db.commit()
    db.refresh(r)
    return repo_out(db, r)


@router.get("/repositories/{repository_id}", response_model=RepositoryOut)
def get_repository(repository_id: uuid.UUID, ctx: WorkspaceContext = Depends(workspace_access("viewer")), db: Session = Depends(get_db)) -> RepositoryOut:
    return repo_out(db, load(db, Repository, ctx.workspace.id, repository_id))


@router.patch("/repositories/{repository_id}", response_model=RepositoryOut)
def update_repository(repository_id: uuid.UUID, body: RepositoryUpdate, ctx: WorkspaceContext = Depends(workspace_access("manager")), db: Session = Depends(get_db)) -> RepositoryOut:
    r = load(db, Repository, ctx.workspace.id, repository_id, lock=True)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(r, k, v)
    db.commit()
    db.refresh(r)
    return repo_out(db, r)


@router.delete("/repositories/{repository_id}", status_code=204)
def delete_repository(repository_id: uuid.UUID, ctx: WorkspaceContext = Depends(workspace_access("owner")), db: Session = Depends(get_db)):
    r = load(db, Repository, ctx.workspace.id, repository_id, lock=True)
    activity.log(db, ctx.workspace.id, ctx.user.id, "deleted", "repository", r.id, f"deleted repository {r.name}")
    db.delete(r)
    db.commit()


# --- builds ---------------------------------------------------------------------

@router.get("/repositories/{repository_id}/builds", response_model=list[BuildOut])
def list_builds(repository_id: uuid.UUID, ctx: WorkspaceContext = Depends(workspace_access("viewer")), db: Session = Depends(get_db),
                limit: int = Query(default=50, ge=1, le=200)) -> list[BuildOut]:
    load(db, Repository, ctx.workspace.id, repository_id)
    rows = db.scalars(select(Build).where(Build.repository_id == repository_id).order_by(Build.number.desc()).limit(limit))
    return [build_out(b) for b in rows]


@router.post("/repositories/{repository_id}/builds", response_model=BuildOut, status_code=201)
def trigger_build(repository_id: uuid.UUID, body: BuildIn, ctx: WorkspaceContext = Depends(workspace_access("member")), db: Session = Depends(get_db)) -> BuildOut:
    repo = load(db, Repository, ctx.workspace.id, repository_id, lock=True)
    last = db.scalar(select(func.max(Build.number)).where(Build.repository_id == repo.id)) or 0
    b = Build(workspace_id=ctx.workspace.id, repository_id=repo.id, number=last + 1, status="queued",
              triggered_by=ctx.user.id, **body.model_dump())
    db.add(b)
    db.flush()
    activity.log(db, ctx.workspace.id, ctx.user.id, "triggered", "build", b.id, f"triggered build #{b.number} of {repo.name}")
    db.commit()
    db.refresh(b)
    return build_out(b)


@router.post("/repositories/{repository_id}/builds/{build_id}/status", response_model=BuildOut)
def set_build_status(repository_id: uuid.UUID, build_id: uuid.UUID, body: BuildStatusIn,
                     ctx: WorkspaceContext = Depends(workspace_access("member")), db: Session = Depends(get_db)) -> BuildOut:
    load(db, Repository, ctx.workspace.id, repository_id)
    b = load(db, Build, ctx.workspace.id, build_id, lock=True)
    if b.repository_id != repository_id:
        raise HTTPException(404, "not_found")
    b.status = body.status
    b.finished_at = datetime.now(timezone.utc) if body.status in TERMINAL else None
    db.commit()
    db.refresh(b)
    return build_out(b)


# --- releases -------------------------------------------------------------------

@router.get("/repositories/{repository_id}/releases", response_model=list[ReleaseOut])
def list_releases(repository_id: uuid.UUID, ctx: WorkspaceContext = Depends(workspace_access("viewer")), db: Session = Depends(get_db)) -> list[ReleaseOut]:
    load(db, Repository, ctx.workspace.id, repository_id)
    rows = db.scalars(select(Release).where(Release.repository_id == repository_id).order_by(Release.created_at.desc()))
    return [release_out(r) for r in rows]


@router.post("/repositories/{repository_id}/releases", response_model=ReleaseOut, status_code=201)
def create_release(repository_id: uuid.UUID, body: ReleaseIn, ctx: WorkspaceContext = Depends(workspace_access("manager")), db: Session = Depends(get_db)) -> ReleaseOut:
    repo = load(db, Repository, ctx.workspace.id, repository_id, lock=True)
    if db.scalar(select(Release).where(Release.repository_id == repo.id, Release.version == body.version)):
        raise HTTPException(409, "release_exists")
    if body.build_id is not None:
        b = load(db, Build, ctx.workspace.id, body.build_id)
        if b.repository_id != repo.id:
            raise HTTPException(422, {"error": "validation_error", "fields": [{"loc": ["body", "build_id"], "msg": "not a build of this repository"}]})
        if b.status != "success":
            raise HTTPException(409, "build_not_successful")
    r = Release(workspace_id=ctx.workspace.id, repository_id=repo.id, created_by=ctx.user.id, **body.model_dump())
    db.add(r)
    db.flush()
    activity.log(db, ctx.workspace.id, ctx.user.id, "released", "release", r.id, f"released {repo.name} {r.version}")
    db.commit()
    db.refresh(r)
    return release_out(r)


# --- dependency inventory -------------------------------------------------------

@router.get("/repositories/{repository_id}/dependencies", response_model=list[DependencyOut])
def list_dependencies(repository_id: uuid.UUID, ctx: WorkspaceContext = Depends(workspace_access("viewer")), db: Session = Depends(get_db)) -> list[DependencyOut]:
    load(db, Repository, ctx.workspace.id, repository_id)
    rows = db.scalars(select(Dependency).where(Dependency.repository_id == repository_id).order_by(Dependency.ecosystem, Dependency.name))
    return [dep_out(d) for d in rows]


@router.post("/repositories/{repository_id}/dependencies", response_model=DependencyOut, status_code=201)
def add_dependency(repository_id: uuid.UUID, body: DependencyIn, ctx: WorkspaceContext = Depends(workspace_access("manager")), db: Session = Depends(get_db)) -> DependencyOut:
    repo = load(db, Repository, ctx.workspace.id, repository_id, lock=True)
    existing = db.scalar(select(Dependency).where(
        Dependency.repository_id == repo.id, Dependency.ecosystem == body.ecosystem, Dependency.name == body.name))
    if existing:
        existing.version = body.version
        db.commit()
        db.refresh(existing)
        return dep_out(existing)
    d = Dependency(workspace_id=ctx.workspace.id, repository_id=repo.id, **body.model_dump())
    db.add(d)
    db.commit()
    db.refresh(d)
    return dep_out(d)


@router.delete("/repositories/{repository_id}/dependencies/{dependency_id}", status_code=204)
def remove_dependency(repository_id: uuid.UUID, dependency_id: uuid.UUID, ctx: WorkspaceContext = Depends(workspace_access("manager")), db: Session = Depends(get_db)):
    load(db, Repository, ctx.workspace.id, repository_id)
    d = load(db, Dependency, ctx.workspace.id, dependency_id, lock=True)
    if d.repository_id != repository_id:
        raise HTTPException(404, "not_found")
    db.delete(d)
    db.commit()


# --- dashboard ------------------------------------------------------------------

@router.get("/dashboard", response_model=DashboardOut)
def dashboard(ctx: WorkspaceContext = Depends(workspace_access("viewer")), db: Session = Depends(get_db)) -> DashboardOut:
    ws = ctx.workspace.id
    by_status = dict(db.execute(select(Build.status, func.count()).where(Build.workspace_id == ws).group_by(Build.status)).all())
    recent = db.scalars(select(Build).where(Build.workspace_id == ws).order_by(Build.created_at.desc()).limit(8))
    recent_acts = db.scalars(select(Activity).where(Activity.workspace_id == ws).order_by(Activity.id.desc()).limit(10))
    return DashboardOut(
        repositories=db.scalar(select(func.count()).select_from(Repository).where(Repository.workspace_id == ws)),
        builds_by_status=by_status,
        releases=db.scalar(select(func.count()).select_from(Release).where(Release.workspace_id == ws)),
        recent_builds=[build_out(b) for b in recent],
        recent_activity=[activity_out(db, a) for a in recent_acts],
    )
