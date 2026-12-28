import { PageHead } from "@/components/ui";
import { CopilotPanel } from "@/components/copilot/CopilotPanel";

export default function AssistantPage() {
  return (
    <div>
      <PageHead
        title="Constraint co-pilot"
        text="Describe a change in your own words. You see exactly what will change and approve it; the assistant never edits the timetable itself."
      />
      <CopilotPanel />
    </div>
  );
}
