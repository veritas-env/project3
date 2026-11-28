"""Request and response bodies. Every input is length- and format-bounded and
unknown fields are rejected."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[A-Za-z0-9.-]{1,189}\.[A-Za-z]{2,24}$")

Role = Literal["viewer", "member", "manager", "owner"]
InviteRole = Literal["viewer", "member", "manager"]
Visibility = Literal["private", "internal"]
BuildStatus = Literal["queued", "running", "success", "failed"]
Ecosystem = Literal["npm", "pypi", "maven", "go", "cargo"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def normalize_email(v: str) -> str:
    v = v.strip().lower()
    if len(v) > 254 or not _EMAIL_RE.match(v):
        raise ValueError("invalid email address")
    return v


# --- auth -----------------------------------------------------------------------

class LoginIn(StrictModel):
    email: str = Field(max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return normalize_email(v)


class PasswordChangeIn(StrictModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    is_platform_admin: bool


class SessionOut(BaseModel):
    user: UserOut
    csrf_token: str


# --- workspaces, members, invitations ------------------------------------------

class WorkspaceOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    role: str


class MemberOut(BaseModel):
    user_id: uuid.UUID
    display_name: str
    email: str
    job_title: str | None
    role: str
    joined_at: datetime


class RoleIn(StrictModel):
    role: Role


class InvitationIn(StrictModel):
    email: str = Field(max_length=254)
    role: InviteRole = "member"

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        return normalize_email(v)


class InvitationOut(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    expires_at: datetime
    created_at: datetime


class InvitationCreated(InvitationOut):
    invite_url: str  # shown once to the inviter; the token isn't stored in clear


class InvitationPreview(BaseModel):
    workspace_name: str
    email: str
    role: str
    account_exists: bool


class InvitationTokenIn(StrictModel):
    token: str = Field(min_length=20, max_length=100)


class InvitationRegisterIn(InvitationTokenIn):
    display_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=128)


# --- repositories, builds, releases, dependencies -------------------------------

class RepositoryIn(StrictModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9._-]{0,79}$")
    description: str = Field(default="", max_length=300)
    default_branch: str = Field(default="main", min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._/-]{1,80}$")
    visibility: Visibility = "private"


class RepositoryUpdate(StrictModel):
    description: str | None = Field(default=None, max_length=300)
    default_branch: str | None = Field(default=None, min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._/-]{1,80}$")
    visibility: Visibility | None = None


class RepositoryOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    default_branch: str
    visibility: str
    created_by: uuid.UUID | None
    created_at: datetime
    build_count: int = 0
    release_count: int = 0


class BuildIn(StrictModel):
    commit_sha: str = Field(min_length=7, max_length=40, pattern=r"^[0-9a-f]{7,40}$")
    branch: str = Field(default="main", min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._/-]{1,80}$")


class BuildStatusIn(StrictModel):
    status: BuildStatus


class BuildOut(BaseModel):
    id: uuid.UUID
    repository_id: uuid.UUID
    number: int
    commit_sha: str
    branch: str
    status: str
    triggered_by: uuid.UUID | None
    created_at: datetime
    finished_at: datetime | None


class ReleaseIn(StrictModel):
    version: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9.+-]{0,39}$")
    notes: str = Field(default="", max_length=10_000)
    build_id: uuid.UUID | None = None


class ReleaseOut(BaseModel):
    id: uuid.UUID
    repository_id: uuid.UUID
    version: str
    notes: str
    build_id: uuid.UUID | None
    created_by: uuid.UUID | None
    created_at: datetime


class DependencyIn(StrictModel):
    ecosystem: Ecosystem = "npm"
    name: str = Field(min_length=1, max_length=120, pattern=r"^[A-Za-z0-9@][A-Za-z0-9._/@-]{0,119}$")
    version: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9][A-Za-z0-9.+-]{0,39}$")


class DependencyOut(BaseModel):
    id: uuid.UUID
    repository_id: uuid.UUID
    ecosystem: str
    name: str
    version: str
    created_at: datetime


class ActivityOut(BaseModel):
    id: int
    at: datetime
    actor_id: uuid.UUID | None
    actor_name: str | None
    verb: str
    object_type: str
    object_id: uuid.UUID | None
    summary: str
    link: str | None


class DashboardOut(BaseModel):
    repositories: int
    builds_by_status: dict[str, int]
    releases: int
    recent_builds: list[BuildOut]
    recent_activity: list[ActivityOut]


# --- platform admin -------------------------------------------------------------

class EventOut(BaseModel):
    id: int
    at: datetime
    type: str
    severity: str
    actor_user_id: uuid.UUID | None
    workspace_id: uuid.UUID | None
    ip: str | None
    request_id: str | None
    detail: dict


class AlertOut(BaseModel):
    id: int
    at: datetime
    rule: str
    severity: str
    summary: str
    event_id: int | None
    status: str
