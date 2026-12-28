"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useAction } from "@/lib/useAsync";
import { DAYS, type Assignment, type GridSlot, type Rule } from "@/lib/types";
import { Card, ErrorText } from "@/components/ui";

/** Lock, move or release the selected session. Takes effect at the next solve. */
export function SessionInspector({ runId, session, grid, rules, onChanged, onClose }: {
  runId: string;
  session: Assignment;
  grid: GridSlot[];
  rules: Rule[];
  onChanged: () => void;
  onClose: () => void;
}) {
  const [target, setTarget] = useState("");
  const { busy, error, run } = useAction();
  const pins = rules.filter((r) =>
    r.type === "PIN_SESSION" && r.params.requirement_id === session.requirement_id &&
    r.params.day === session.day && r.params.slot_index === session.slot_index);
  const key = { requirement_id: session.requirement_id, day: session.day, slot_index: session.slot_index };

  const act = async (action: () => Promise<unknown>) => {
    if (await run(action)) onChanged();
  };

  return (
    <Card
      title={`${session.subject_name} — ${session.class_name}`}
      hint={`${DAYS[session.day - 1]} ${session.start_time}-${session.end_time} · ${session.teacher_name} · ${session.room_name}`}
      actions={<button className="icon-btn" aria-label="Close" onClick={onClose}>✕</button>}
    >
      <div className="inline-form">
        {pins.length ? (
          <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => act(() => Promise.all(pins.map((p) => api.deleteRule(p.id))))}>
            Unlock
          </button>
        ) : (
          <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => act(() => api.pin(runId, key))}>
            🔒 Lock here
          </button>
        )}
        <select aria-label="Move to" value={target} onChange={(e) => setTarget(e.target.value)}>
          <option value="">Move to…</option>
          {grid.map((s) => (
            <option key={`${s.day}:${s.slot_index}`} value={`${s.day}:${s.slot_index}`}>
              {DAYS[s.day - 1]} {s.start_time}
            </option>
          ))}
        </select>
        <button
          className="btn btn-primary btn-sm"
          disabled={busy || !target}
          onClick={() => {
            const [day, slot] = target.split(":").map(Number);
            act(() => api.pin(runId, { ...key, target_day: day, target_slot_index: slot }));
          }}
        >
          Lock at new time
        </button>
      </div>
      <p className="manager-hint">Locks are applied the next time you re-solve.</p>
      <ErrorText>{error}</ErrorText>
    </Card>
  );
}
