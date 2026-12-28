import type { ReactNode } from "react";
import { MODES, type Mode } from "@/lib/types";

export function PageHead({ title, text }: { title: string; text: string }) {
  return (
    <div className="app-page-head">
      <h1>{title}</h1>
      <p>{text}</p>
    </div>
  );
}

export function ErrorText({ children }: { children: ReactNode }) {
  return children ? <p className="form-error" role="alert">{children}</p> : null;
}

export function Card({ title, hint, actions, children }: {
  title: string;
  hint?: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h4>{title}</h4>
          {hint && <p className="manager-hint">{hint}</p>}
        </div>
        {actions && <div className="quick-links">{actions}</div>}
      </div>
      {children}
    </section>
  );
}

export function ModeSelect({ value, onChange }: { value: Mode; onChange: (mode: Mode) => void }) {
  return (
    <select aria-label="Schedule mode" value={value} onChange={(e) => onChange(e.target.value as Mode)}>
      {MODES.map((m) => (
        <option key={m.value} value={m.value}>{m.label}</option>
      ))}
    </select>
  );
}

export function Badge({ tone, children }: { tone: "ok" | "warn" | "bad" | "plain"; children: ReactNode }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}
