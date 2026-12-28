import { DAYS, type Assignment, type Change, type Run } from "@/lib/types";
import { Badge } from "@/components/ui";

const METRICS: Record<string, string> = {
  sessions_placed: "Sessions placed",
  teacher_dead_hours: "Teacher dead hours",
  vacataire_dead_hours: "Vacataire dead hours",
  class_dead_hours: "Class dead hours",
  heavy_slots_in_afternoon: "Heavy hours in afternoon",
  sessions_moved: "Sessions moved",
};

export function RunReport({ run }: { run: Run }) {
  const result = run.result_json;
  const solved = run.status === "OPTIMAL" || run.status === "FEASIBLE";
  return (
    <>
      <div className={`status-banner ${solved ? "success" : "error"}`}>
        <Badge tone={solved ? "ok" : "bad"}>{run.status ?? run.state}</Badge> {run.message}
        {run.solve_time_ms !== null && ` (${(run.solve_time_ms / 1000).toFixed(1)} s)`}
      </div>
      {solved && result && (
        <div className="stat-grid compact">
          {Object.entries(result.metrics).map(([key, value]) => (
            <div className="stat-card" key={key}>
              <div className="stat-value">{value}</div>
              <div className="stat-label">{METRICS[key] ?? key}</div>
            </div>
          ))}
        </div>
      )}
      {result?.diagnostics.map((d, i) => (
        <div key={i} className={`diff-line ${d.severity === "ERROR" ? "remove" : "change"}`}>
          <strong>!</strong>
          <div>
            <span dir="auto">{d.message}</span>
            {d.suggestion && <span className="meta">{d.suggestion}</span>}
          </div>
        </div>
      ))}
    </>
  );
}

const when = (a: Assignment) => `${DAYS[a.day - 1]} ${a.start_time}, ${a.room_name}`;

export function ChangeList({ changes }: { changes: Change[] }) {
  if (changes.length === 0) return <p className="manager-empty">Identical to the compared timetable.</p>;
  return (
    <div className="table-wrap scroll">
      <table className="schedule">
        <thead>
          <tr><th>Change</th><th>Lesson</th><th>Teacher</th><th>Before</th><th>After</th></tr>
        </thead>
        <tbody>
          {changes.map((c, i) => {
            const any = (c.after ?? c.before)!;
            return (
              <tr key={i}>
                <td>{c.kind.replace("_", " ")}</td>
                <td>{any.class_name} · {any.subject_name}</td>
                <td>{any.teacher_name}</td>
                <td>{c.before ? when(c.before) : "—"}</td>
                <td>{c.after ? when(c.after) : "—"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
