"use client";

import { api } from "@/lib/api";
import { useAction } from "@/lib/useAsync";
import type { Preset, Rule } from "@/lib/types";
import { Badge, Card, ErrorText } from "@/components/ui";

export function RuleList({ rules, presets, onChanged }: { rules: Rule[]; presets: Preset[]; onChanged: () => void }) {
  const { busy, error, run } = useAction();
  const act = async (action: () => Promise<unknown>) => {
    if (await run(action)) onChanged();
  };

  return (
    <Card title={`Active constraint profile (${rules.length})`} hint="Everything the solver must respect, including locked sessions.">
      <div className="quick-links" style={{ marginBottom: 14 }}>
        {presets.map((p) => (
          <button key={p.key} className="btn btn-secondary btn-sm" title={p.description} disabled={busy} onClick={() => act(() => api.applyPreset(p.key))}>
            + {p.label}
          </button>
        ))}
      </div>
      <div className="manager-list tall">
        {rules.length === 0 && <p className="manager-empty">No rules yet. Teacher limits and room types still apply.</p>}
        {rules.map((rule) => (
          <div className={`manager-row ${rule.enabled ? "" : "muted"}`} key={rule.id}>
            <label className="checkbox" title="Enabled">
              <input type="checkbox" checked={rule.enabled} disabled={busy} onChange={(e) => act(() => api.updateRule(rule.id, { enabled: e.target.checked }))} />
            </label>
            <div className="rule-text">
              <span>{rule.description}</span>
              {rule.problems.length > 0 && <span className="form-error">Ignored: {rule.problems.join(" ")}</span>}
              {rule.source === "AI" && rule.note && <span className="meta">“{rule.note}”</span>}
            </div>
            <Badge tone={rule.is_hard ? "plain" : "warn"}>{rule.is_hard ? "hard" : "soft"}</Badge>
            <Badge tone="plain">{rule.source.toLowerCase()}</Badge>
            <button className="icon-btn" aria-label="Delete rule" disabled={busy} onClick={() => act(() => api.deleteRule(rule.id))}>✕</button>
          </div>
        ))}
      </div>
      <ErrorText>{error}</ErrorText>
    </Card>
  );
}
