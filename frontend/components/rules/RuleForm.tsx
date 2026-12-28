"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useAction } from "@/lib/useAsync";
import { DAYS, ROOM_TYPES, type Mode, type Roster, type RuleType } from "@/lib/types";
import { Card, ErrorText } from "@/components/ui";

const KINDS: { value: Exclude<RuleType, "PIN_SESSION">; label: string; targets: string[] }[] = [
  { value: "BLOCK_TIME", label: "Block a time window", targets: ["TEACHER", "CLASS", "ROOM", "SUBJECT", "ROOM_TYPE", "ALL"] },
  { value: "MAX_DAILY_SLOTS", label: "Limit hours per day", targets: ["TEACHER", "CLASS"] },
  { value: "MAX_CONSECUTIVE", label: "Limit back-to-back hours", targets: ["TEACHER", "CLASS"] },
  { value: "MIN_FREE_DAYS", label: "Require free days", targets: ["TEACHER"] },
];

const TARGET_LABELS: Record<string, string> = {
  TEACHER: "Teacher", CLASS: "Class", ROOM: "Room", SUBJECT: "Subject", ROOM_TYPE: "Room type", ALL: "Whole school",
};

function targetOptions(type: string, roster: Roster): { value: string; label: string }[] {
  const named = (values: string[]) => values.map((v) => ({ value: v, label: v }));
  if (type === "TEACHER") return roster.teachers.map((t) => ({ value: t.id, label: t.full_name }));
  if (type === "ROOM") return roster.rooms.map((r) => ({ value: r.id, label: r.name }));
  if (type === "CLASS") return named([...new Set(roster.class_groups.map((g) => g.class_name))]);
  if (type === "SUBJECT") return named([...new Set(roster.requirements.map((r) => r.subject_name))].sort());
  if (type === "ROOM_TYPE") return named(ROOM_TYPES);
  return [];
}

export function RuleForm({ roster, onSaved }: { roster: Roster; onSaved: () => void }) {
  const [kind, setKind] = useState(KINDS[0].value);
  const [targetType, setTargetType] = useState("TEACHER");
  const [target, setTarget] = useState("");
  const [days, setDays] = useState<number[]>([]);
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [amount, setAmount] = useState(4);
  const [hard, setHard] = useState(true);
  const [mode, setMode] = useState<Mode | "">("");
  const { busy, error, run } = useAction();

  const spec = KINDS.find((k) => k.value === kind)!;
  const optionalTarget = kind === "MAX_DAILY_SLOTS" || kind === "MAX_CONSECUTIVE";

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const base = { target_type: targetType, target_id: targetType === "ALL" ? null : target || null };
    const params =
      kind === "BLOCK_TIME"
        ? { ...base, days, start_time: start || null, end_time: end || null }
        : kind === "MIN_FREE_DAYS"
          ? { ...base, days_count: amount }
          : { ...base, max_slots: amount };
    const isHard = hard || targetType === "ROOM";
    if (await run(() => api.createRule({ type: kind, params, is_hard: isHard, mode: mode || null }))) onSaved();
  }

  return (
    <Card title="Add a rule" hint="Hard rules are never broken. Preferences are followed when possible.">
      <form className="inline-form" onSubmit={submit}>
        <select
          aria-label="Rule type"
          value={kind}
          onChange={(e) => {
            const next = KINDS.find((k) => k.value === e.target.value)!;
            setKind(next.value);
            if (!next.targets.includes(targetType)) { setTargetType(next.targets[0]); setTarget(""); }
          }}
        >
          {KINDS.map((k) => <option key={k.value} value={k.value}>{k.label}</option>)}
        </select>
        <select aria-label="Applies to" value={targetType} onChange={(e) => { setTargetType(e.target.value); setTarget(""); }}>
          {spec.targets.map((t) => <option key={t} value={t}>{TARGET_LABELS[t]}</option>)}
        </select>
        {targetType !== "ALL" && (
          <select aria-label="Target" value={target} required={!optionalTarget} onChange={(e) => setTarget(e.target.value)}>
            <option value="">{optionalTarget ? "Every one" : "Choose…"}</option>
            {targetOptions(targetType, roster).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
          </select>
        )}

        {kind === "BLOCK_TIME" ? (
          <>
            <div className="day-picker">
              {DAYS.map((d, i) => (
                <label key={d} className="checkbox">
                  <input
                    type="checkbox"
                    checked={days.includes(i + 1)}
                    onChange={(e) => setDays(e.target.checked ? [...days, i + 1] : days.filter((x) => x !== i + 1))}
                  />
                  {d.slice(0, 3)}
                </label>
              ))}
            </div>
            <label className="stacked"><span>From</span><input type="time" value={start} onChange={(e) => setStart(e.target.value)} /></label>
            <label className="stacked"><span>To</span><input type="time" value={end} onChange={(e) => setEnd(e.target.value)} /></label>
          </>
        ) : (
          <label className="stacked">
            <span>{kind === "MIN_FREE_DAYS" ? "Free days" : "Hours"}</span>
            <input type="number" min={1} max={kind === "MIN_FREE_DAYS" ? 5 : 12} className="field-sm" value={amount} onChange={(e) => setAmount(Number(e.target.value))} />
          </label>
        )}

        <select aria-label="Weeks" value={mode} onChange={(e) => setMode(e.target.value as Mode | "")}>
          <option value="">All week types</option>
          <option value="STANDARD">Standard only</option>
          <option value="RAMADAN">Ramadan only</option>
          <option value="EXAM">Exam week only</option>
        </select>
        <label className="checkbox">
          <input type="checkbox" checked={!hard && targetType !== "ROOM"} disabled={targetType === "ROOM"} onChange={(e) => setHard(!e.target.checked)} />
          Preference only
        </label>
        <button className="btn btn-primary btn-sm" disabled={busy}>Add rule</button>
      </form>
      <ErrorText>{error}</ErrorText>
    </Card>
  );
}
