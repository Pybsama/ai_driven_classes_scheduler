"use client";

import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useAsync";
import type { Assignment, Change, Run, RunSummary } from "@/lib/types";
import { Card, ErrorText } from "@/components/ui";
import { entities, entityKey, type View } from "@/components/schedule/layout";
import { ChangeList } from "@/components/schedule/RunReport";
import { SessionInspector } from "@/components/schedule/SessionInspector";
import { TimetableGrid } from "@/components/schedule/TimetableGrid";

export function TimetableViewer({ run, comparable }: { run: Run; comparable: RunSummary[] }) {
  const result = run.result_json!;
  const [view, setView] = useState<View>("class");
  const [entity, setEntity] = useState("");
  const [selected, setSelected] = useState<Assignment | null>(null);
  const [against, setAgainst] = useState(run.base_run_id ?? "");
  const [changes, setChanges] = useState<Change[] | null>(null);
  const rules = useLoad(api.rules);
  const action = useAction();

  const options = useMemo(() => entities(view, result), [view, result]);
  const current = options.some((o) => o.id === entity) ? entity : options[0]?.id ?? "";

  useEffect(() => {
    setChanges(null);
    if (against) action.run(async () => setChanges((await api.diff(run.id, against)).changes));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [against, run.id]);

  const changed = useMemo(
    () => new Set((changes ?? []).flatMap((c) =>
      c.after ? [`${c.after.requirement_id}:${c.after.day}:${c.after.slot_index}`] : [])),
    [changes],
  );

  return (
    <>
      <div className="calendar-toolbar">
        <select aria-label="View by" value={view} onChange={(e) => { setView(e.target.value as View); setEntity(""); setSelected(null); }}>
          <option value="class">By class</option>
          <option value="teacher">By teacher</option>
          <option value="room">By room</option>
        </select>
        <select aria-label="Show" value={current} onChange={(e) => { setEntity(e.target.value); setSelected(null); }}>
          {options.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </select>
        <span className="toolbar-spacer" />
        {(["xlsx", "pdf"] as const).map((format) => (
          <span key={format} className="export-pair">
            <button className="btn btn-secondary btn-sm" disabled={action.busy} onClick={() => action.run(() => api.exportRun(run.id, format, view, current))}>
              This {format.toUpperCase()}
            </button>
            <button className="btn btn-secondary btn-sm" disabled={action.busy} onClick={() => action.run(() => api.exportRun(run.id, format, view))}>
              All {view === "class" ? "classes" : `${view}s`} {format.toUpperCase()}
            </button>
          </span>
        ))}
      </div>
      <ErrorText>{action.error || rules.error}</ErrorText>
      {selected && (
        <SessionInspector
          key={`${selected.requirement_id}:${selected.day}:${selected.slot_index}`}
          runId={run.id}
          session={selected}
          grid={result.grid}
          rules={rules.data ?? []}
          onChanged={rules.reload}
          onClose={() => setSelected(null)}
        />
      )}
      <TimetableGrid
        result={result}
        view={view}
        entity={current}
        selected={selected}
        changed={changed}
        onSelect={(a) => { setSelected(a); setEntity(entityKey(view, a)); }}
      />
      {comparable.length > 0 && (
        <Card
          title="Changes between timetables"
          hint="Moved sessions are outlined in the grid."
          actions={
            <select aria-label="Compare with" value={against} onChange={(e) => setAgainst(e.target.value)}>
              <option value="">Compare with…</option>
              {comparable.map((r) => (
                <option key={r.id} value={r.id}>{new Date(r.created_at).toLocaleString()}</option>
              ))}
            </select>
          }
        >
          {changes && <ChangeList changes={changes} />}
        </Card>
      )}
    </>
  );
}
