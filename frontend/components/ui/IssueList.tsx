import { Badge } from "@/components/ui";
import type { Issue } from "@/lib/types";

const LIMIT = 100;

export function IssueList({ issues }: { issues: Issue[] }) {
  if (issues.length === 0) return <p className="manager-empty">No data problems found.</p>;
  return (
    <div className="table-wrap scroll">
      <table className="schedule">
        <thead>
          <tr><th>Level</th><th>Where</th><th>Problem</th></tr>
        </thead>
        <tbody>
          {issues.slice(0, LIMIT).map((issue, i) => (
            <tr key={i}>
              <td><Badge tone={issue.severity === "ERROR" ? "bad" : "warn"}>{issue.severity.toLowerCase()}</Badge></td>
              <td>{issue.sheet ? `${issue.sheet}${issue.row ? `, row ${issue.row}` : ""}` : "—"}</td>
              <td className="wrap">{issue.message}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {issues.length > LIMIT && <p className="manager-empty">…and {issues.length - LIMIT} more.</p>}
    </div>
  );
}
