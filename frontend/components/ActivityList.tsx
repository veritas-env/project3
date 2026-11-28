"use client";

import { timeAgo, type ActivityItem } from "@/lib/api";

export function ActivityList({ items }: { items: ActivityItem[] }) {
  if (items.length === 0) return <p className="text-sm text-slate-500">No activity yet.</p>;
  return (
    <ul className="divide-y divide-slate-100 text-sm">
      {items.map((a) => (
        <li key={a.id} className="flex items-center justify-between gap-3 py-2">
          <span>
            <span className="font-medium">{a.actor_name ?? "Someone"}</span> {a.summary}
          </span>
          <span className="shrink-0 text-slate-500">{timeAgo(a.at)}</span>
        </li>
      ))}
    </ul>
  );
}
