// Week-grid layout, matching backend/app/export/layout.py.
import type { Assignment, EngineResult } from "@/lib/types";

export type View = "class" | "teacher" | "room";

export const entityKey = (view: View, a: Assignment) =>
  view === "class" ? a.class_name : view === "teacher" ? a.teacher_id : a.room_id;

export function entities(view: View, result: EngineResult): { id: string; label: string }[] {
  const found = new Map<string, string>();
  for (const a of result.assignments) {
    found.set(entityKey(view, a),
      view === "class" ? a.class_name : view === "teacher" ? a.teacher_name : a.room_name);
  }
  return [...found].map(([id, label]) => ({ id, label }))
    .sort((a, b) => a.label.localeCompare(b.label, undefined, { numeric: true }));
}

export type Block = { row: number; column: number; span: number; sessions: Assignment[] };

export function layout(result: EngineResult, view: View, entity: string) {
  const days = [...new Set(result.grid.map((s) => s.day))].sort();
  const periods = [...new Set(result.grid.map((s) => `${s.start_time}-${s.end_time}`))].sort();
  const rowOf = new Map(result.grid.map((s) => [`${s.day}:${s.slot_index}`, periods.indexOf(`${s.start_time}-${s.end_time}`)]));
  const open = new Set(result.grid.map((s) => `${rowOf.get(`${s.day}:${s.slot_index}`)}:${days.indexOf(s.day)}`));

  const occupants = new Map<string, Assignment[]>();
  for (const a of result.assignments) {
    if (entityKey(view, a) !== entity) continue;
    for (let i = 0; i < a.duration_slots; i++) {
      const key = `${rowOf.get(`${a.day}:${a.slot_index + i}`)}:${days.indexOf(a.day)}`;
      occupants.set(key, [...(occupants.get(key) ?? []), a]);
    }
  }
  const signature = (list: Assignment[] = []) =>
    list.map((a) => `${a.requirement_id}@${a.day}:${a.slot_index}`).sort().join("|");

  const blocks: Block[] = [];
  days.forEach((_, column) => {
    for (let row = 0; row < periods.length;) {
      const here = occupants.get(`${row}:${column}`);
      if (!here) { row++; continue; }
      let span = 1;
      while (signature(occupants.get(`${row + span}:${column}`)) === signature(here)) span++;
      blocks.push({ row, column, span, sessions: [...here].sort((a, b) => a.subgroup.localeCompare(b.subgroup)) });
      row += span;
    }
  });
  return { days, periods, open, blocks };
}
