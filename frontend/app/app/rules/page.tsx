"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/useAsync";
import type { Mode } from "@/lib/types";
import { ErrorText, ModeSelect, PageHead } from "@/components/ui";
import { RuleForm } from "@/components/rules/RuleForm";
import { RuleList } from "@/components/rules/RuleList";
import { SlotsCard } from "@/components/rules/SlotsCard";
import { WeightsCard } from "@/components/rules/WeightsCard";

export default function RulesPage() {
  const [mode, setMode] = useState<Mode>("STANDARD");
  const { data, error, reload } = useLoad(async () => {
    const [roster, rules, presets] = await Promise.all([api.roster(), api.rules(), api.presets()]);
    return { roster, rules, presets };
  });

  return (
    <div>
      <PageHead title="Rules" text="Hard constraints, preferences, priorities and bell times." />
      <ErrorText>{error}</ErrorText>
      {data && (
        <>
          <RuleForm roster={data.roster} onSaved={reload} />
          <RuleList rules={data.rules} presets={data.presets} onChanged={reload} />
        </>
      )}
      <div className="calendar-toolbar">
        <span>Priorities and bell times for:</span>
        <ModeSelect value={mode} onChange={setMode} />
      </div>
      <WeightsCard key={`w-${mode}`} mode={mode} />
      <SlotsCard key={`s-${mode}`} mode={mode} />
    </div>
  );
}
