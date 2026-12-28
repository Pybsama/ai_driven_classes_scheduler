"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { errorText } from "@/lib/useAsync";
import type { Run, RunSummary } from "@/lib/types";

const POLL_MS = 1500;

/** The run history, the selected run, and polling while it is being solved. */
export function useRuns() {
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [selectedId, setSelectedId] = useState("");
  const [run, setRun] = useState<Run | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async (select?: string) => {
    try {
      const list = await api.runs();
      setRuns(list);
      setSelectedId((current) => select ?? (list.some((r) => r.id === current) ? current : list[0]?.id ?? ""));
      setError(null);
    } catch (err) {
      setError(errorText(err));
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    setRun(null);
    if (!selectedId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const next = await api.run(selectedId);
        if (cancelled) return;
        setRun(next);
        setError(null);
        if (next.state === "QUEUED" || next.state === "RUNNING") timer = setTimeout(poll, POLL_MS);
        else setRuns((list) => list?.map((r) => (r.id === next.id ? next : r)) ?? list);
      } catch (err) {
        if (cancelled) return;
        setError(errorText(err));
        timer = setTimeout(poll, POLL_MS * 3);
      }
    };
    poll();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [selectedId]);

  return { runs, run, selectedId, setSelectedId, refresh, error };
}
