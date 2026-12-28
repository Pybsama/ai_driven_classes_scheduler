"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/useAsync";
import { ErrorText, PageHead } from "@/components/ui";
import { IssueList } from "@/components/ui/IssueList";
import { ImportCard } from "@/components/data/ImportCard";
import { RosterTable } from "@/components/data/RosterTable";
import { TABLES } from "@/components/data/columns";

export default function DataPage() {
  const [tab, setTab] = useState(0);
  const { data, error, reload } = useLoad(async () => {
    const [roster, overview] = await Promise.all([api.roster(), api.overview()]);
    return { roster, issues: overview.issues };
  });

  return (
    <div>
      <PageHead title="School data" text="Teachers, rooms, classes and the lessons the timetable must place." />
      <ImportCard onImported={reload} />
      <ErrorText>{error}</ErrorText>
      {data && (
        <>
          <details className="card">
            <summary>Data quality: {data.issues.length} warning(s)</summary>
            <IssueList issues={data.issues} />
          </details>
          <div className="tabs" role="tablist">
            {TABLES.map((t, i) => (
              <button key={t.kind} role="tab" aria-selected={i === tab} className={i === tab ? "active" : ""} onClick={() => setTab(i)}>
                {t.title}
              </button>
            ))}
          </div>
          <RosterTable key={TABLES[tab].kind} {...TABLES[tab]} roster={data.roster} onChanged={reload} />
        </>
      )}
    </div>
  );
}
