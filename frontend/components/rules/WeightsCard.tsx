"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useAsync";
import type { Mode, Weights } from "@/lib/types";
import { Card, ErrorText } from "@/components/ui";

const LABELS: Record<string, string> = {
  teacher_gap: "Avoid teacher dead hours",
  vacataire_gap_multiplier: "Extra factor for vacataires",
  class_gap: "Avoid class dead hours",
  heavy_late: "Heavy subjects in the morning",
  subject_spread: "Spread a subject over the week",
  day_balance: "Balance class days",
  consecutive: "Avoid long runs for students",
  preference: "Respect stated preferences",
  perturbation: "Keep sessions in place (re-solve)",
  preferred_max_consecutive: "Comfortable back-to-back hours",
};

export function WeightsCard({ mode }: { mode: Mode }) {
  const { data, error, reload } = useLoad(() => api.weights(mode), [mode]);
  const [weights, setWeights] = useState<Weights | null>(null);
  const action = useAction();
  useEffect(() => setWeights(data?.weights ?? null), [data]);

  const save = async (next: Weights) => {
    if (await action.run(() => api.saveWeights(mode, next))) reload();
  };

  return (
    <Card title="Priorities" hint="Higher numbers matter more. 0 switches a goal off.">
      {weights && (
        <>
          <div className="weights-grid">
            {Object.entries(weights).map(([key, value]) => (
              <label key={key} className="stacked">
                <span>{LABELS[key] ?? key}</span>
                <input type="number" min={0} className="field-sm" value={value} onChange={(e) => setWeights({ ...weights, [key]: Number(e.target.value) })} />
              </label>
            ))}
          </div>
          <div className="quick-links" style={{ marginTop: 14 }}>
            <button className="btn btn-primary btn-sm" disabled={action.busy} onClick={() => save(weights)}>Save priorities</button>
            <button className="btn btn-ghost btn-sm" disabled={action.busy} onClick={() => data && save(data.defaults)}>Restore defaults</button>
          </div>
        </>
      )}
      <ErrorText>{error || action.error}</ErrorText>
    </Card>
  );
}
