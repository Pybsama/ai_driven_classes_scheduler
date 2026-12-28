"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAction, useLoad } from "@/lib/useAsync";
import { DAYS, type Mode, type TimeSlot } from "@/lib/types";
import { Card, ErrorText } from "@/components/ui";

// Editing is per day: "08:00-09:00, 09:00-10:00, 14:00-15:00". Empty = no lessons.
const format = (slots: TimeSlot[], day: number) =>
  slots.filter((s) => s.day_of_week === day).map((s) => `${s.start_time}-${s.end_time}`).join(", ");

function parse(lines: string[]) {
  return lines.flatMap((line, i) =>
    line.split(",").map((p) => p.trim()).filter(Boolean).map((period) => {
      const match = /^(\d{2}:\d{2})\s*-\s*(\d{2}:\d{2})$/.exec(period);
      if (!match) throw new Error(`${DAYS[i]}: “${period}” should look like 08:00-09:00.`);
      return { day_of_week: i + 1, start_time: match[1], end_time: match[2], is_peak_morning: match[1] < "12:00" };
    }),
  );
}

export function SlotsCard({ mode }: { mode: Mode }) {
  const { data, error, reload } = useLoad(() => api.slots(mode), [mode]);
  const [lines, setLines] = useState<string[]>([]);
  const action = useAction();
  useEffect(() => {
    if (data) setLines(DAYS.map((_, i) => format(data.slots, i + 1)));
  }, [data]);

  return (
    <Card
      title="Bell times"
      hint={`${data?.custom ? "Custom times for this school." : "Default template."} A gap longer than 15 minutes counts as a break that double sessions cannot cross.`}
    >
      {lines.map((line, i) => (
        <label key={DAYS[i]} className="slot-line">
          <span>{DAYS[i]}</span>
          <input value={line} onChange={(e) => setLines(lines.map((l, j) => (j === i ? e.target.value : l)))} />
        </label>
      ))}
      <div className="quick-links" style={{ marginTop: 14 }}>
        <button
          className="btn btn-primary btn-sm"
          disabled={action.busy}
          onClick={async () => { if (await action.run(async () => api.saveSlots(mode, parse(lines)))) reload(); }}
        >
          Save bell times
        </button>
        <button
          className="btn btn-ghost btn-sm"
          disabled={action.busy || !data?.custom}
          onClick={async () => { if (await action.run(() => api.resetSlots(mode))) reload(); }}
        >
          Restore template
        </button>
      </div>
      <ErrorText>{error || action.error}</ErrorText>
    </Card>
  );
}
