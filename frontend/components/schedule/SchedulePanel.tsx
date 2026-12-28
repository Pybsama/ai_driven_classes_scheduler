"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useAction } from "@/lib/useAsync";
import type { Mode, RunSummary } from "@/lib/types";
import { ErrorText, ModeSelect } from "@/components/ui";
import { RunReport } from "@/components/schedule/RunReport";
import { TimetableViewer } from "@/components/schedule/TimetableViewer";
import { useRuns } from "@/components/schedule/useRuns";

const solved = (r: RunSummary) => r.status === "OPTIMAL" || r.status === "FEASIBLE";
const label = (r: RunSummary) =>
  `${new Date(r.created_at).toLocaleString()} · ${r.mode.toLowerCase()} · ${(r.status ?? r.state).toLowerCase()}`;

export function SchedulePanel() {
  const { runs, run, selectedId, setSelectedId, refresh, error } = useRuns();
  const [mode, setMode] = useState<Mode>("STANDARD");
  const [timeLimit, setTimeLimit] = useState(30);
  const action = useAction();

  const working = run?.state === "QUEUED" || run?.state === "RUNNING";
  const canResolve = run !== null && solved(run) && run.mode === mode;

  const start = (baseRunId?: string) =>
    action.run(async () => {
      const created = await api.createRun({ mode, time_limit_seconds: timeLimit, base_run_id: baseRunId });
      await refresh(created.id);
    });

  return (
    <div>
      <div className="calendar-toolbar">
        <ModeSelect value={mode} onChange={setMode} />
        <label className="checkbox">
          Time limit
          <select value={timeLimit} onChange={(e) => setTimeLimit(Number(e.target.value))}>
            {[15, 30, 60, 120, 300].map((s) => <option key={s} value={s}>{s} s</option>)}
          </select>
        </label>
        <button className="btn btn-primary" disabled={action.busy || working} onClick={() => start()}>
          New timetable
        </button>
        <button
          className="btn btn-secondary"
          disabled={action.busy || working || !canResolve}
          title="Apply the latest rules and locks while moving as few sessions as possible"
          onClick={() => start(run!.id)}
        >
          Re-solve with minimal changes
        </button>
      </div>

      {runs && runs.length > 0 && (
        <div className="calendar-toolbar">
          <select aria-label="Timetable" value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
            {runs.map((r) => <option key={r.id} value={r.id}>{label(r)}</option>)}
          </select>
          <button
            className="btn btn-ghost btn-sm"
            disabled={action.busy || !selectedId}
            onClick={() => {
              if (window.confirm("Delete this timetable?")) {
                action.run(async () => { await api.deleteRun(selectedId); await refresh(); });
              }
            }}
          >
            Delete
          </button>
        </div>
      )}
      <ErrorText>{error || action.error}</ErrorText>

      {runs?.length === 0 && (
        <div className="empty-state">No timetable yet. Import your school data, then press “New timetable”.</div>
      )}
      {working && <div className="status-banner info" role="status">Solving… this takes up to the time limit.</div>}
      {run && !working && (
        <>
          <RunReport run={run} />
          {solved(run) && run.result_json && (
            <TimetableViewer
              key={run.id}
              run={run}
              comparable={(runs ?? []).filter((r) => r.id !== run.id && r.mode === run.mode && solved(r))}
            />
          )}
        </>
      )}
    </div>
  );
}
