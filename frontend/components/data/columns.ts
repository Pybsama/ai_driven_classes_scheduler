// One declarative description per roster table drives both the listing and the form.
import { ROOM_TYPES, type RecordKind, type Roster } from "@/lib/types";

export type Option = { value: string; label: string };
export type Column = {
  key: string;
  label: string;
  type: "text" | "number" | "select" | "checkbox";
  options?: (roster: Roster) => Option[];
  initial?: string | number | boolean;
  optional?: boolean; // an empty input is sent as null
};

const plain = (values: string[]) => () => values.map((v) => ({ value: v, label: v }));

export function groupLabel(roster: Roster, id: string): string {
  const g = roster.class_groups.find((g) => g.id === id);
  if (!g) return "?";
  return g.subgroup === "FULL" ? g.class_name : `${g.class_name} (${g.subgroup === "GRP_A" ? "A" : "B"})`;
}

export const TABLES: { kind: RecordKind; title: string; columns: Column[] }[] = [
  {
    kind: "teachers",
    title: "Teachers",
    columns: [
      { key: "code", label: "Code", type: "text", initial: "" },
      { key: "full_name", label: "Name", type: "text", initial: "" },
      { key: "employment_type", label: "Contract", type: "select", initial: "FULL_TIME",
        options: () => [{ value: "FULL_TIME", label: "Full time" }, { value: "VACATAIRE_PART_TIME", label: "Vacataire" }] },
      { key: "max_weekly_slots", label: "Max / week", type: "number", initial: 18 },
      { key: "max_daily_slots", label: "Max / day", type: "number", initial: 6 },
      { key: "max_gaps_per_day", label: "Max gaps / day", type: "number", initial: "", optional: true },
    ],
  },
  {
    kind: "rooms",
    title: "Rooms",
    columns: [
      { key: "name", label: "Name", type: "text", initial: "" },
      { key: "room_type", label: "Type", type: "select", initial: "STANDARD", options: plain(ROOM_TYPES) },
      { key: "capacity", label: "Seats per class", type: "number", initial: 30, optional: true },
      { key: "max_parallel_classes", label: "Classes at once", type: "number", initial: 1 },
      { key: "subject", label: "Only for subject", type: "text", initial: "" },
    ],
  },
  {
    kind: "class_groups",
    title: "Classes and groups",
    columns: [
      { key: "class_name", label: "Class", type: "text", initial: "" },
      { key: "subgroup", label: "Group", type: "select", initial: "FULL", options: plain(["FULL", "GRP_A", "GRP_B"]) },
      { key: "grade_level", label: "Grade", type: "text", initial: "" },
      { key: "track", label: "Track", type: "text", initial: "" },
      { key: "student_count", label: "Students", type: "number", initial: 28 },
    ],
  },
  {
    kind: "requirements",
    title: "Lessons to place",
    columns: [
      { key: "class_group_id", label: "Class", type: "select", initial: "",
        options: (r) => r.class_groups.map((g) => ({ value: g.id, label: groupLabel(r, g.id) })) },
      { key: "subject_name", label: "Subject", type: "text", initial: "" },
      { key: "teacher_id", label: "Teacher", type: "select", initial: "",
        options: (r) => r.teachers.map((t) => ({ value: t.id, label: t.full_name })) },
      { key: "required_room_type", label: "Room type", type: "select", initial: "STANDARD", options: plain(ROOM_TYPES) },
      { key: "sessions_per_week", label: "Per week", type: "number", initial: 1 },
      { key: "duration_slots", label: "Slots", type: "number", initial: 1 },
      { key: "heavy_subject", label: "Heavy", type: "checkbox", initial: false },
      { key: "fortnightly", label: "A/B every 2 weeks", type: "checkbox", initial: false },
      { key: "pair_label", label: "Lab pair", type: "text", initial: "" },
      { key: "mode", label: "Only in", type: "select", initial: "", optional: true,
        options: () => [{ value: "", label: "Normal weeks" }, { value: "STANDARD", label: "Standard" },
          { value: "RAMADAN", label: "Ramadan" }, { value: "EXAM", label: "Exam week" }] },
    ],
  },
];
