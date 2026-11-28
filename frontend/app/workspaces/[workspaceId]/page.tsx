"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { ActivityList } from "@/components/ActivityList";
import { api, errorMessage, fmtDate, STATUS_LABEL, type BuildStatus, type Dashboard } from "@/lib/api";
import { shortSha } from "@/lib/format";
import { useWorkspace, wsBase } from "@/lib/useWorkspace";

const ORDER: BuildStatus[] = ["queued", "running", "success", "failed"];

export default function OverviewPage({ params }: { params: Promise<{ workspaceId: string }> }) {
  const { workspaceId } = use(params);
  const { workspace, error, setError } = useWorkspace(workspaceId);
  const [d, setD] = useState<Dashboard | null>(null);

  useEffect(() => {
    api<Dashboard>(`${wsBase(workspaceId)}/dashboard`).then(setD).catch((e) => setError(errorMessage(e)));
  }, [workspaceId, setError]);

  const base = `/workspaces/${encodeURIComponent(workspaceId)}`;
  return (
    <Shell workspace={workspace}>
      {error && <p className="error mb-4">{error}</p>}
      <h1 className="mb-6">Overview</h1>
      {d && (
        <>
          <div className="mb-6 grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
            <Stat label="Repositories" value={d.repositories} />
            <Stat label="Releases" value={d.releases} />
            {ORDER.map((s) => <Stat key={s} label={STATUS_LABEL[s]} value={d.builds_by_status[s] ?? 0} warn={s === "failed" && (d.builds_by_status[s] ?? 0) > 0} />)}
          </div>
          <div className="grid gap-6 lg:grid-cols-3">
            <section className="card lg:col-span-2">
              <h2 className="mb-3">Recent builds</h2>
              {d.recent_builds.length === 0 && <p className="text-sm text-slate-500">No builds yet.</p>}
              <ul className="divide-y divide-slate-100">
                {d.recent_builds.map((b) => (
                  <li key={b.id} className="flex items-center justify-between gap-3 py-2 text-sm">
                    <Link href={`${base}/repositories/${encodeURIComponent(b.repository_id)}`} className="hover:underline">
                      <span className="mr-2 font-mono text-xs text-slate-500">#{b.number} · {shortSha(b.commit_sha)}</span>{b.branch}
                    </Link>
                    <span className="shrink-0 text-slate-500">{STATUS_LABEL[b.status]} · {fmtDate(b.created_at)}</span>
                  </li>
                ))}
              </ul>
            </section>
            <section className="card">
              <h2 className="mb-3">Builds by status</h2>
              <ul className="space-y-2 text-sm">
                {ORDER.map((s) => (
                  <li key={s} className="flex justify-between gap-2">
                    <span>{STATUS_LABEL[s]}</span>
                    <span className="shrink-0 text-slate-500">{d.builds_by_status[s] ?? 0}</span>
                  </li>
                ))}
              </ul>
            </section>
            <section className="card lg:col-span-3">
              <h2 className="mb-3">Recent activity</h2>
              <ActivityList items={d.recent_activity} />
            </section>
          </div>
        </>
      )}
    </Shell>
  );
}

function Stat({ label, value, warn }: { label: string; value: number; warn?: boolean }) {
  return (
    <div className="card p-4">
      <div className={`text-2xl font-semibold ${warn ? "text-red-700" : ""}`}>{value}</div>
      <div className="text-xs text-slate-500">{label}</div>
    </div>
  );
}
