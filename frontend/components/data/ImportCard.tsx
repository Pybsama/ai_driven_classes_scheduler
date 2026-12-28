"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useAction } from "@/lib/useAsync";
import type { ImportReport } from "@/lib/types";
import { Card, ErrorText } from "@/components/ui";
import { IssueList } from "@/components/ui/IssueList";

const LABELS: Record<string, string> = {
  teachers: "Teachers", rooms: "Rooms", class_groups: "Class groups", requirements: "Lessons",
};

export function ImportCard({ onImported }: { onImported: () => void }) {
  const [files, setFiles] = useState<File[]>([]);
  const [replace, setReplace] = useState(true);
  const [report, setReport] = useState<ImportReport | null>(null);
  const { busy, error, run } = useAction();

  const check = (nextFiles: File[], nextReplace: boolean) => {
    setReport(null);
    if (nextFiles.length) run(async () => setReport(await api.previewImport(nextFiles, nextReplace)));
  };

  const removed = report ? Object.values(report.changes).reduce((n, c) => n + c.removed, 0) : 0;

  async function commit() {
    if (removed && !window.confirm(`This import deletes ${removed} existing record(s). Continue?`)) return;
    await run(async () => {
      const result = await api.commitImport(files, replace);
      setReport(result);
      if (result.committed) onImported();
    });
  }

  return (
    <Card
      title="Import from Excel or CSV"
      hint="Upload one workbook, or several CSV files (teachers, rooms, classes, lessons). Nothing is saved until you confirm."
      actions={
        <>
          <button className="btn btn-ghost btn-sm" onClick={() => run(api.downloadTemplate)}>Blank template</button>
          <button className="btn btn-ghost btn-sm" onClick={() => run(api.downloadSample)}>Sample school</button>
          <button className="btn btn-ghost btn-sm" onClick={() => run(api.downloadRoster)}>Current data</button>
        </>
      }
    >
      <div className="inline-form">
        <input
          type="file"
          accept=".xlsx,.xlsm,.csv"
          multiple
          aria-label="Spreadsheet files"
          onChange={(e) => {
            const picked = Array.from(e.target.files ?? []);
            setFiles(picked);
            check(picked, replace);
          }}
        />
        <label className="checkbox">
          <input
            type="checkbox"
            checked={replace}
            onChange={(e) => {
              setReplace(e.target.checked);
              check(files, e.target.checked);
            }}
          />
          Replace all school data (unticked: add and update only)
        </label>
      </div>
      <ErrorText>{error}</ErrorText>
      {busy && <p className="manager-empty">Checking…</p>}

      {report && (
        <>
          <div className={`status-banner ${report.committed ? "success" : report.ok ? "info" : "error"}`}>
            {report.committed
              ? "Imported."
              : report.ok
                ? "The files are valid. Review the changes, then confirm."
                : "Fix the errors below and upload again. Nothing was saved."}
          </div>
          <div className="change-summary">
            {Object.entries(report.changes).map(([kind, c]) => (
              <span key={kind}>
                <strong>{LABELS[kind]}</strong> +{c.added} / ~{c.updated} / −{c.removed}
              </span>
            ))}
          </div>
          <IssueList issues={report.issues} />
          {report.ok && !report.committed && (
            <button className="btn btn-primary" style={{ marginTop: 14 }} onClick={commit} disabled={busy}>
              Confirm import
            </button>
          )}
        </>
      )}
    </Card>
  );
}
