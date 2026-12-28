"use client";

import { useEffect, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { DEMO_MODE, supabase } from "@/lib/supabaseClient";
import { Sidebar } from "@/components/Sidebar";

export default function AppLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [email, setEmail] = useState<string | null>(DEMO_MODE ? "Demo mode (no sign-in)" : null);

  useEffect(() => {
    if (DEMO_MODE) return;
    supabase.auth.getSession().then(({ data }) => {
      if (!data.session) router.replace("/login");
      else setEmail(data.session.user.email ?? "");
    });
    const { data: listener } = supabase.auth.onAuthStateChange((_event, session) => {
      if (!session) router.replace("/login");
      else setEmail(session.user.email ?? "");
    });
    return () => listener.subscription.unsubscribe();
  }, [router]);

  if (email === null) {
    return <div className="loading-shell">Loading...</div>;
  }

  return (
    <div className="app-root">
      <Sidebar email={email} canSignOut={!DEMO_MODE} />
      <main className="app-main">{children}</main>
    </div>
  );
}
