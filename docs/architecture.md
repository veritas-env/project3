# Architecture

See the trust-boundary diagram in `security-model.md` §1.

- **Frontend**: Next.js App Router. Pages: workspaces, overview dashboard, repositories,
  repository detail (builds, releases, dependency inventory), team & invitations, and an
  invitation landing page (`/invite#<token>`).
- **Backend**: FastAPI app factory (`app.main:create_app`). Routers: `auth`, `workspaces`
  (members), `invitations`, `devops` (repositories, builds, releases, dependencies,
  dashboard), `admin` (security events, alerts).
- **Data model**: `workspaces` → `memberships(role)`, `invitations`, `repositories` →
  `builds`, `releases`, `dependencies`; `activity` (business feed); `security_events`
  (append-only) and `alerts`.
- **Roles**: viewer < member < manager < owner (see README). Platform admins see
  security events and alerts only.
- **Builds**: a build starts `queued`; a contributor advances its status
  (`running` → `success`/`failed`). A release can only be cut from a `success` build of the
  same repository.
- **Demo data**: `python -m app.cli seed-demo` (see `app/demo_data.py`).
