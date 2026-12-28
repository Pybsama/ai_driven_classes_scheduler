"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useAsync";
import type { Mode } from "@/lib/types";
import { ErrorText, ModeSelect } from "@/components/ui";
import { ProposalCard } from "@/components/copilot/ProposalCard";

const EXAMPLES = [
  "Block teacher T01 on Tuesday 08:00-10:00",
  "Les profs : pas plus de 5 heures par jour",
  "T02 ma ynajemch nhar el jom3a",
  "الأستاذ T03 يفضل ما يقريش بعد 16:00",
];

export function CopilotPanel() {
  const [message, setMessage] = useState("");
  const [mode, setMode] = useState<Mode>("STANDARD");
  const [approved, setApproved] = useState(false);
  const proposals = useLoad(api.proposals);
  const { busy, error, run } = useAction();

  async function submit() {
    if (!message.trim()) return;
    setApproved(false);
    if (await run(() => api.propose(message, mode))) {
      setMessage("");
      proposals.reload();
    }
  }

  async function decide(id: string, decision: "approve" | "reject") {
    const done = await run(() => api.decide(id, decision));
    if (done && decision === "approve") setApproved(true);
    proposals.reload();
  }

  return (
    <div>
      <div className="chat-box">
        <textarea
          rows={3}
          dir="auto"
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) submit(); }}
          placeholder="Français, English, العربية or Derja — one rule per line works best"
          aria-label="Constraint request"
        />
        <div className="chat-actions">
          <ModeSelect value={mode} onChange={setMode} />
          <button className="btn btn-primary" onClick={submit} disabled={busy}>
            {busy ? "Working…" : "Preview change"}
          </button>
        </div>
      </div>
      <div className="quick-links" style={{ margin: "12px 0 24px" }}>
        {EXAMPLES.map((example) => (
          <button key={example} className="btn btn-ghost btn-sm" dir="auto" onClick={() => setMessage(example)}>{example}</button>
        ))}
      </div>
      <ErrorText>{error || proposals.error}</ErrorText>
      {approved && (
        <div className="status-banner success">
          Applied. <Link href="/app/schedule">Re-solve the timetable</Link> to see the effect with minimal changes.
        </div>
      )}
      {proposals.data?.map((p) => (
        <ProposalCard key={p.id} proposal={p} busy={busy} onDecide={(d) => decide(p.id, d)} />
      ))}
      {proposals.data?.length === 0 && <div className="empty-state">No requests yet.</div>}
    </div>
  );
}
