import type { Proposal } from "@/lib/types";
import { Badge } from "@/components/ui";

const SYMBOL = { add: "+", remove: "−", change: "~" };

export function ProposalCard({ proposal, busy, onDecide }: {
  proposal: Proposal;
  busy: boolean;
  onDecide: (decision: "approve" | "reject") => void;
}) {
  const pending = proposal.state === "PENDING";
  return (
    <section className="card">
      <div className="card-head">
        <p dir="auto">“{proposal.request_text}”</p>
        <div className="quick-links">
          <Badge tone="plain">{proposal.provider}</Badge>
          {!pending && <Badge tone={proposal.state === "APPROVED" ? "ok" : "plain"}>{proposal.state.toLowerCase()}</Badge>}
        </div>
      </div>
      {proposal.diff.map((entry, i) => (
        <div key={i} className={`diff-line ${entry.action}`}>
          <strong>{SYMBOL[entry.action]}</strong>
          <div>
            <span>{entry.description}</span>
            {entry.detail && <span className="meta">{entry.detail}</span>}
          </div>
        </div>
      ))}
      {proposal.clarification && <div className="status-banner info" dir="auto">{proposal.clarification}</div>}
      {proposal.warnings.map((w) => <p key={w} className="manager-hint">{w}</p>)}
      {pending && proposal.diff.length > 0 && (
        <div className="quick-links" style={{ marginTop: 14 }}>
          <button className="btn btn-primary btn-sm" disabled={busy} onClick={() => onDecide("approve")}>Approve and apply</button>
          <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => onDecide("reject")}>Discard</button>
        </div>
      )}
    </section>
  );
}
