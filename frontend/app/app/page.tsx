"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useAsync";
import { ErrorText, PageHead } from "@/components/ui";

const STATS: [string, string][] = [
  ["teachers", "Teachers"], ["rooms", "Rooms"], ["classes", "Classes"],
  ["weekly_sessions", "Weekly sessions"], ["rules", "Rules"],
];

export default function OverviewPage() {
  const { data, error, reload } = useLoad(api.overview);
  const [name, setName] = useState<string | null>(null);
  const action = useAction();
  const latest = data?.latest_run;
  const hasData = (data?.counts.lessons ?? 0) > 0;

  return (
    <div>
      <PageHead title={data?.school.name ?? "Overview"} text="Where your data and your latest timetable stand." />
      <ErrorText>{error || action.error}</ErrorText>

      <div className="stat-grid">
        {STATS.map(([key, label]) => (
          <div className="stat-card" key={key}>
            <div className="stat-value">{data?.counts[key] ?? "—"}</div>
            <div className="stat-label">{label}</div>
          </div>
        ))}
      </div>

      {data && !hasData && (
        <div className="empty-state" style={{ marginBottom: 28 }}>
          Start by importing your teachers, rooms, classes and lessons from a spreadsheet.
        </div>
      )}
      {data && hasData && (
        <div className="status-banner info" style={{ marginBottom: 28 }}>
          {latest ? `Latest timetable: ${(latest.status ?? latest.state).toLowerCase()}. ` : "No timetable generated yet. "}
          {data.issues.length > 0 && `${data.issues.length} data warning(s) to review.`}
        </div>
      )}

      <div className="quick-links">
        <Link href="/app/data" className={`btn ${hasData ? "btn-secondary" : "btn-primary"}`}>School data</Link>
        <Link href="/app/rules" className="btn btn-secondary">Rules</Link>
        <Link href="/app/assistant" className="btn btn-secondary">Co-pilot</Link>
        <Link href="/app/schedule" className={`btn ${hasData ? "btn-primary" : "btn-secondary"}`}>Timetables</Link>
      </div>

      <form
        className="inline-form"
        style={{ marginTop: 36 }}
        onSubmit={async (e) => {
          e.preventDefault();
          if (name?.trim() && (await action.run(() => api.updateSchool({ name: name.trim() })))) reload();
        }}
      >
        <label className="stacked">
          <span>School name (printed on exports)</span>
          <input value={name ?? data?.school.name ?? ""} onChange={(e) => setName(e.target.value)} />
        </label>
        <button className="btn btn-secondary btn-sm" disabled={action.busy}>Rename</button>
      </form>
    </div>
  );
}
