"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { supabase } from "@/lib/supabaseClient";
import { Logo } from "@/components/Logo";

const NAV_ITEMS = [
  { href: "/app", label: "Overview" },
  { href: "/app/data", label: "School data" },
  { href: "/app/rules", label: "Rules" },
  { href: "/app/assistant", label: "Co-pilot" },
  { href: "/app/schedule", label: "Timetables" },
];

export function Sidebar({ email, canSignOut }: { email: string; canSignOut: boolean }) {
  const pathname = usePathname();

  return (
    <aside className="app-sidebar">
      <div className="app-sidebar-logo">
        <Logo />
      </div>
      <nav className="app-nav">
        {NAV_ITEMS.map((item) => {
          const isActive = pathname === item.href;
          return (
            <Link key={item.href} href={item.href} className={`app-nav-link ${isActive ? "active" : ""}`}>
              <span className="dot" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>
      <div className="app-sidebar-footer">
        <p className="app-sidebar-email">{email}</p>
        {canSignOut && (
          <button className="btn btn-ghost btn-sm" onClick={() => supabase.auth.signOut()}>
            Sign out
          </button>
        )}
      </div>
    </aside>
  );
}
