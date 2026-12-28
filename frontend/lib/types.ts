// Mirrors backend/app/domain and backend/app/engine/types.py.

export type Mode = "STANDARD" | "RAMADAN" | "EXAM";
export type Subgroup = "FULL" | "GRP_A" | "GRP_B";
export type RoomType = "STANDARD" | "LAB_PHYSICS" | "LAB_SCIENCE" | "LAB_INFO" | "LAB_TECH" | "GYM";
export type RecordKind = "teachers" | "rooms" | "class_groups" | "requirements";

export const MODES: { value: Mode; label: string }[] = [
  { value: "STANDARD", label: "Standard week" },
  { value: "RAMADAN", label: "Ramadan week" },
  { value: "EXAM", label: "Exam / devoir week" },
];
export const ROOM_TYPES: RoomType[] = ["STANDARD", "LAB_PHYSICS", "LAB_SCIENCE", "LAB_INFO", "LAB_TECH", "GYM"];
export const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];

export type Teacher = {
  id: string;
  code: string;
  full_name: string;
  employment_type: "FULL_TIME" | "VACATAIRE_PART_TIME";
  max_weekly_slots: number;
  max_daily_slots: number;
  max_gaps_per_day: number | null;
};
export type Room = {
  id: string;
  name: string;
  room_type: RoomType;
  capacity: number | null;
  max_parallel_classes: number;
  subject: string;
};
export type ClassGroup = {
  id: string;
  grade_level: string;
  track: string;
  class_name: string;
  subgroup: Subgroup;
  student_count: number;
};
export type Requirement = {
  id: string;
  class_group_id: string;
  subject_name: string;
  teacher_id: string;
  required_room_type: RoomType;
  sessions_per_week: number;
  duration_slots: number;
  heavy_subject: boolean;
  mode: Mode | null;
  fortnightly: boolean;
  pair_label: string;
};
export type Roster = {
  teachers: Teacher[];
  rooms: Room[];
  class_groups: ClassGroup[];
  requirements: Requirement[];
};

export type Issue = {
  severity: "ERROR" | "WARNING";
  code: string;
  message: string;
  sheet: string;
  row: number | null;
  column: string;
};
export type ImportReport = {
  ok: boolean;
  committed: boolean;
  issues: Issue[];
  counts: Record<string, number>;
  changes: Record<string, { added: number; updated: number; removed: number }>;
};

export type TimeSlot = {
  day_of_week: number;
  slot_index: number;
  start_time: string;
  end_time: string;
  is_peak_morning: boolean;
};

export type RuleType = "BLOCK_TIME" | "MAX_DAILY_SLOTS" | "MAX_CONSECUTIVE" | "MIN_FREE_DAYS" | "PIN_SESSION";
export type Rule = {
  id: string;
  type: RuleType;
  mode: Mode | null;
  is_hard: boolean;
  weight: number | null;
  enabled: boolean;
  source: "UI" | "AI" | "PRESET" | "IMPORT";
  note: string;
  params: Record<string, unknown>;
  description: string;
  problems: string[];
};
export type Preset = { key: string; label: string; description: string };
export type Weights = Record<string, number>;

export type Proposal = {
  id: string;
  mode: Mode;
  request_text: string;
  provider: string;
  state: "PENDING" | "APPROVED" | "REJECTED";
  diff: { action: "add" | "remove" | "change"; description: string; detail: string }[];
  clarification: string;
  warnings: string[];
  created_at: string;
};

export type Assignment = {
  requirement_id: string;
  class_name: string;
  subgroup: Subgroup;
  subject_name: string;
  teacher_id: string;
  teacher_name: string;
  room_id: string;
  room_name: string;
  day: number;
  slot_index: number;
  duration_slots: number;
  start_time: string;
  end_time: string;
  pinned: boolean;
  rotation: string; // fortnightly labs: "A/B" or "B/A" (week 1 / week 2)
};
export type Diagnostic = {
  severity: "ERROR" | "WARNING" | "INFO";
  code: string;
  message: string;
  suggestion: string;
  rule_ids: string[];
};
export type GridSlot = { day: number; slot_index: number; start_time: string; end_time: string };
export type EngineResult = {
  assignments: Assignment[];
  penalties: Record<string, number>;
  metrics: Record<string, number>;
  diagnostics: Diagnostic[];
  grid: GridSlot[];
};
export type RunSummary = {
  id: string;
  mode: Mode;
  state: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED";
  status: "OPTIMAL" | "FEASIBLE" | "INFEASIBLE" | "UNKNOWN" | "MODEL_INVALID" | null;
  message: string;
  solve_time_ms: number | null;
  objective_score: number | null;
  base_run_id: string | null;
  created_at: string;
};
export type Run = RunSummary & { result_json: EngineResult | null };
export type Change = {
  kind: "moved" | "room_changed" | "added" | "removed";
  before: Assignment | null;
  after: Assignment | null;
};

export type Overview = {
  school: { name: string; track_type: string };
  counts: Record<string, number>;
  issues: Issue[];
  latest_run: RunSummary | null;
};
