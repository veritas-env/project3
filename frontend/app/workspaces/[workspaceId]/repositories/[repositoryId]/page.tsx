"use client";

import { use, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import {
  api, errorMessage, fmtDate, RANK, STATUS_LABEL,
  type Build, type Dependency, type Release, type Repository,
} from "@/lib/api";
import { shortSha } from "@/lib/format";
import { useWorkspace, wsBase } from "@/lib/useWorkspace";

export default function RepositoryPage({ params }: { params: Promise<{ workspaceId: string; repositoryId: string }> }) {
  const { workspaceId, repositoryId } = use(params);
  const { workspace, error, setError } = useWorkspace(workspaceId);
  const [repo, setRepo] = useState<Repository | null>(null);
  const [builds, setBuilds] = useState<Build[]>([]);
  const [releases, setReleases] = useState<Release[]>([]);
  const [deps, setDeps] = useState<Dependency[]>([]);
  const [sha, setSha] = useState("");
  const [branch, setBranch] = useState("main");

  const api3 = wsBase(workspaceId) + `/repositories/${encodeURIComponent(repositoryId)}`;
  const role = workspace?.role;
  const canBuild = role ? RANK[role] >= RANK.member : false;

  function load() {
    api<Repository>(api3).then(setRepo).catch((e) => setError(errorMessage(e)));
    api<Build[]>(`${api3}/builds`).then(setBuilds).catch(() => {});
    api<Release[]>(`${api3}/releases`).then(setReleases).catch(() => {});
    api<Dependency[]>(`${api3}/dependencies`).then(setDeps).catch(() => {});
  }
  useEffect(load, [workspaceId, repositoryId, setError]);

  async function trigger(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api(`${api3}/builds`, { method: "POST", json: { commit_sha: sha, branch } });
      setSha("");
      load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function advance(b: Build, status: Build["status"]) {
    try {
      await api(`${api3}/builds/${b.id}/status`, { method: "POST", json: { status } });
      load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <Shell workspace={workspace}>
      {error && <p className="error mb-4">{error}</p>}
      {repo && (
        <>
          <div className="mb-6 flex items-start justify-between gap-3">
            <div>
              <h1>{repo.name}</h1>
              <p className="text-sm text-slate-600">{repo.description || "No description."}</p>
              <p className="mt-1 text-xs text-slate-500">Default branch <span className="font-mono">{repo.default_branch}</span> · {repo.visibility}</p>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <section className="card lg:col-span-2">
              <h2 className="mb-3">Builds</h2>
              {canBuild && (
                <form onSubmit={trigger} className="mb-4 grid gap-2 sm:grid-cols-[1fr_1fr_auto]">
                  <input className="input font-mono" placeholder="commit sha (hex)" value={sha} required
                         pattern="[0-9a-f]{7,40}" onChange={(e) => setSha(e.target.value.toLowerCase())} />
                  <input className="input" placeholder="branch" value={branch} required
                         onChange={(e) => setBranch(e.target.value)} />
                  <button className="btn" type="submit">Trigger build</button>
                </form>
              )}
              <ul className="divide-y divide-slate-100 text-sm">
                {builds.length === 0 && <li className="py-2 text-slate-500">No builds yet.</li>}
                {builds.map((b) => (
                  <li key={b.id} className="flex items-center justify-between gap-3 py-2">
                    <span><span className="mr-2 font-mono text-xs text-slate-500">#{b.number} · {shortSha(b.commit_sha)}</span>{b.branch}</span>
                    <span className="flex items-center gap-2">
                      <span className={`rounded px-2 py-0.5 text-xs ${badge(b.status)}`}>{STATUS_LABEL[b.status]}</span>
                      {canBuild && (b.status === "queued" || b.status === "running") && (
                        <>
                          {b.status === "queued" && <button className="btn-quiet" onClick={() => advance(b, "running")}>Start</button>}
                          <button className="btn-quiet" onClick={() => advance(b, "success")}>Pass</button>
                          <button className="btn-quiet" onClick={() => advance(b, "failed")}>Fail</button>
                        </>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            </section>

            <section className="card">
              <h2 className="mb-3">Dependencies</h2>
              <ul className="space-y-1 text-sm">
                {deps.length === 0 && <li className="text-slate-500">None recorded.</li>}
                {deps.map((d) => (
                  <li key={d.id} className="flex justify-between gap-2">
                    <span className="font-mono">{d.name}</span>
                    <span className="shrink-0 text-slate-500">{d.ecosystem} {d.version}</span>
                  </li>
                ))}
              </ul>
            </section>

            <section className="card lg:col-span-3">
              <h2 className="mb-3">Releases</h2>
              <ul className="divide-y divide-slate-100 text-sm">
                {releases.length === 0 && <li className="py-2 text-slate-500">No releases yet.</li>}
                {releases.map((r) => (
                  <li key={r.id} className="flex items-center justify-between gap-3 py-2">
                    <span className="font-medium">{r.version}</span>
                    <span className="shrink-0 text-slate-500">{fmtDate(r.created_at)}</span>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        </>
      )}
    </Shell>
  );
}

function badge(status: Build["status"]): string {
  return {
    queued: "bg-slate-100 text-slate-600",
    running: "bg-amber-100 text-amber-800",
    success: "bg-green-100 text-green-800",
    failed: "bg-red-100 text-red-800",
  }[status];
}
