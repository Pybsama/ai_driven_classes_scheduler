import { DAYS, type Assignment, type EngineResult } from "@/lib/types";
import { layout, type View } from "@/components/schedule/layout";

const sessionId = (a: Assignment) => `${a.requirement_id}:${a.day}:${a.slot_index}`;

export function TimetableGrid({ result, view, entity, selected, changed, onSelect }: {
  result: EngineResult;
  view: View;
  entity: string;
  selected: Assignment | null;
  changed: Set<string>;
  onSelect: (a: Assignment) => void;
}) {
  const { days, periods, open, blocks } = layout(result, view, entity);

  return (
    <div className="calendar-wrap">
      <div
        className="calendar-grid timetable"
        style={{
          gridTemplateColumns: `96px repeat(${days.length}, minmax(130px, 1fr))`,
          gridTemplateRows: `auto repeat(${periods.length}, minmax(58px, auto))`,
        }}
      >
        <div className="calendar-day-header" style={{ gridColumn: 1, gridRow: 1 }} />
        {days.map((day, i) => (
          <div className="calendar-day-header" key={day} style={{ gridColumn: i + 2, gridRow: 1 }}>{DAYS[day - 1]}</div>
        ))}
        {periods.map((period, row) => (
          <div className="calendar-time-label" key={period} style={{ gridColumn: 1, gridRow: row + 2 }}>{period}</div>
        ))}
        {periods.flatMap((_, row) =>
          days.map((day, column) => (
            <div
              key={`${row}-${day}`}
              className={`calendar-cell ${open.has(`${row}:${column}`) ? "" : "calendar-closed"}`}
              style={{ gridColumn: column + 2, gridRow: row + 2 }}
            />
          )),
        )}
        {blocks.map((block) => (
          <div
            key={`${block.row}-${block.column}`}
            className="session-stack"
            style={{ gridColumn: block.column + 2, gridRow: `${block.row + 2} / span ${block.span}` }}
          >
            {block.sessions.map((a) => {
              const [week1, week2] = a.rotation.split("/");
              const group = a.rotation
                ? `wk1 ${week1} · wk2 ${week2}`
                : a.subgroup === "FULL" ? "" : a.subgroup === "GRP_A" ? "Gr. A" : "Gr. B";
              const title = view === "class" ? a.subject_name : `${a.class_name} ${group}`;
              const second = view === "class" ? a.teacher_name : a.subject_name;
              const third = view === "room" ? a.teacher_name : a.room_name;
              const isSelected = selected !== null && sessionId(selected) === sessionId(a);
              return (
                <button
                  key={sessionId(a)}
                  className={`calendar-session ${isSelected ? "selected" : ""} ${changed.has(sessionId(a)) ? "changed" : ""}`}
                  onClick={() => onSelect(a)}
                  title={`${a.subject_name} · ${a.class_name} ${group} · ${a.teacher_name} · ${a.room_name} · ${a.start_time}-${a.end_time}`}
                >
                  <strong dir="auto">{a.pinned ? "🔒 " : ""}{title}{view === "class" && group ? ` (${group})` : ""}</strong>
                  <span dir="auto">{second}</span>
                  <span dir="auto">{third}</span>
                </button>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}
