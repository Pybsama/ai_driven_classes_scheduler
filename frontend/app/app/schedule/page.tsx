import { PageHead } from "@/components/ui";
import { SchedulePanel } from "@/components/schedule/SchedulePanel";

export default function SchedulePage() {
  return (
    <div>
      <PageHead title="Timetables" text="Generate, inspect, lock sessions, re-solve and export." />
      <SchedulePanel />
    </div>
  );
}
