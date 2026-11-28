"use client";

import Link from "next/link";
import { use, useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { api, errorMessage, fmtDate, RANK, type Repository, type Visibility } from "@/lib/api";
import { taglineLines } from "@/lib/format";
import { useWorkspace, wsBase } from "@/lib/useWorkspace";

export default function RepositoriesPage({ params }: { params: Promise<{ workspaceId: string }> }) {
  const { workspaceId } = use(params);
  const { workspace, error, setError } = useWorkspace(workspaceId);
  const [items, setItems] = useState<Repository[] | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [visibility, setVisibility] = useState<Visibility>("private");

  const base = `/workspaces/${encodeURIComponent(workspaceId)}`;
  const canManage = workspace ? RANK[workspace.role] >= RANK.manager : false;

  function load() {
    api<Repository[]>(`${wsBase(workspaceId)}/repositories`).then(setItems).catch((e) => setError(errorMessage(e)));
  }
  useEffect(load, [workspaceId, setError]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api(`${wsBase(workspaceId)}/repositories`, { method: "POST", json: { name, description, visibility } });
      setName(""); setDescription(""); setVisibility("private");
      load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <Shell workspace={workspace}>
      {error && <p className="error mb-4">{error}</p>}
      <h1 className="mb-6">Repositories</h1>

      {canManage && (
        <form onSubmit={create} className="card mb-6 grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
          <input className="input" placeholder="repository-name" value={name} required
                 pattern="[a-z0-9][a-z0-9._-]*" maxLength={80} onChange={(e) => setName(e.target.value)} />
          <input className="input" placeholder="Short description" value={description} maxLength={300}
                 onChange={(e) => setDescription(e.target.value)} />
          <div className="flex gap-2">
            <select className="input" value={visibility} onChange={(e) => setVisibility(e.target.value as Visibility)}>
              <option value="private">Private</option>
              <option value="internal">Internal</option>
            </select>
            <button className="btn" type="submit">Create</button>
          </div>
        </form>
      )}

      {items?.length === 0 && (
        <div className="card text-sm text-slate-600">
          <p className="mb-2 font-medium text-slate-800">No repositories yet.</p>
          {taglineLines().map((line, i) => <p key={i}>{line}</p>)}
        </div>
      )}

      <ul className="grid gap-4 sm:grid-cols-2">
        {items?.map((r) => (
          <li key={r.id}>
            <Link href={`${base}/repositories/${encodeURIComponent(r.id)}`} className="card block h-full hover:border-indigo-300">
              <div className="flex items-start justify-between gap-2">
                <div className="font-medium">{r.name}</div>
                <span className="rounded bg-slate-100 px-2 py-0.5 text-xs capitalize text-slate-600">{r.visibility}</span>
              </div>
              {r.description && <p className="mt-2 text-sm text-slate-600">{r.description}</p>}
              <p className="mt-3 text-xs text-slate-500">{r.build_count} builds · {r.release_count} releases · created {fmtDate(r.created_at)}</p>
            </Link>
          </li>
        ))}
      </ul>
    </Shell>
  );
}
