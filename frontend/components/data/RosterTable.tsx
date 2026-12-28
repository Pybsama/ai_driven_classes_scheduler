"use client";

import { useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAction } from "@/lib/useAsync";
import type { RecordKind, Roster } from "@/lib/types";
import { Card, ErrorText } from "@/components/ui";
import type { Column } from "@/components/data/columns";

type Row = Record<string, unknown> & { id: string };
type Draft = Record<string, string | number | boolean>;
const PAGE = 50;

export function RosterTable({ kind, title, columns, roster, onChanged }: {
  kind: RecordKind;
  title: string;
  columns: Column[];
  roster: Roster;
  onChanged: () => void;
}) {
  const empty = () => Object.fromEntries(columns.map((c) => [c.key, c.initial ?? ""])) as Draft;
  const [draft, setDraft] = useState<Draft>(empty);
  const [editing, setEditing] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const [showAll, setShowAll] = useState(false);
  const { busy, error, run } = useAction();

  const display = (row: Row, column: Column) => {
    const value = row[column.key];
    if (column.type === "checkbox") return value ? "Yes" : "";
    if (column.options) {
      return column.options(roster).find((o) => o.value === (value ?? ""))?.label ?? "—";
    }
    return value === null || value === "" ? "—" : String(value);
  };

  const rows = useMemo(() => {
    const all = roster[kind] as unknown as Row[];
    const wanted = filter.trim().toLowerCase();
    return wanted ? all.filter((r) => columns.some((c) => display(r, c).toLowerCase().includes(wanted))) : all;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [roster, kind, filter]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const body = Object.fromEntries(columns.map((c) => {
      const value = draft[c.key];
      if (c.optional && value === "") return [c.key, null];
      return [c.key, c.type === "number" ? Number(value) : value];
    }));
    const saved = await run(() =>
      editing ? api.updateRecord(kind, editing, body) : api.createRecord(kind, body));
    if (saved) {
      setEditing(null);
      setDraft(empty());
      onChanged();
    }
  }

  async function remove(row: Row) {
    const cascade = kind === "teachers" || kind === "class_groups" ? " Their lessons are deleted too." : "";
    if (!window.confirm(`Delete this record?${cascade}`)) return;
    if (await run(() => api.deleteRecord(kind, row.id))) onChanged();
  }

  return (
    <Card
      title={`${title} (${roster[kind].length})`}
      actions={<input className="filter" placeholder="Filter…" value={filter} onChange={(e) => setFilter(e.target.value)} />}
    >
      <div className="table-wrap scroll">
        <table className="schedule">
          <thead>
            <tr>
              {columns.map((c) => <th key={c.key}>{c.label}</th>)}
              <th />
            </tr>
          </thead>
          <tbody>
            {(showAll ? rows : rows.slice(0, PAGE)).map((row) => (
              <tr key={row.id} className={editing === row.id ? "selected" : ""}>
                {columns.map((c) => <td key={c.key}>{display(row, c)}</td>)}
                <td className="row-actions">
                  <button
                    className="icon-btn"
                    onClick={() => {
                      setEditing(row.id);
                      setDraft(Object.fromEntries(columns.map((c) => [c.key, (row[c.key] ?? "") as string])));
                    }}
                  >
                    Edit
                  </button>
                  <button className="icon-btn" aria-label="Delete" onClick={() => remove(row)}>✕</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!showAll && rows.length > PAGE && (
        <button className="btn btn-ghost btn-sm" onClick={() => setShowAll(true)}>Show all {rows.length}</button>
      )}

      <form className="inline-form add-form" onSubmit={submit}>
        {columns.map((c) => (
          <label key={c.key} className={c.type === "checkbox" ? "checkbox" : "stacked"}>
            {c.type !== "checkbox" && <span>{c.label}</span>}
            {c.type === "select" ? (
              <select
                value={String(draft[c.key] ?? "")}
                required={!c.optional}
                onChange={(e) => setDraft({ ...draft, [c.key]: e.target.value })}
              >
                {c.initial === "" && !c.optional && <option value="">Choose…</option>}
                {c.options!(roster).map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            ) : c.type === "checkbox" ? (
              <>
                <input
                  type="checkbox"
                  checked={Boolean(draft[c.key])}
                  onChange={(e) => setDraft({ ...draft, [c.key]: e.target.checked })}
                />
                {c.label}
              </>
            ) : (
              <input
                type={c.type}
                min={c.type === "number" ? 0 : undefined}
                className={c.type === "number" ? "field-sm" : undefined}
                value={String(draft[c.key] ?? "")}
                onChange={(e) => setDraft({ ...draft, [c.key]: e.target.value })}
              />
            )}
          </label>
        ))}
        <button className="btn btn-secondary btn-sm" disabled={busy}>{editing ? "Save" : "Add"}</button>
        {editing && (
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => { setEditing(null); setDraft(empty()); }}>
            Cancel
          </button>
        )}
      </form>
      <ErrorText>{error}</ErrorText>
    </Card>
  );
}
