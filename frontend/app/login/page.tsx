"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { supabase } from "@/lib/supabaseClient";
import { Logo } from "@/components/Logo";
import { AuthForm } from "@/components/AuthForm";

export default function LoginPage() {
  const router = useRouter();

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => {
      if (data.session) router.replace("/app");
    });
    const { data: listener } = supabase.auth.onAuthStateChange((_event, session) => {
      if (session) router.replace("/app");
    });
    return () => listener.subscription.unsubscribe();
  }, [router]);

  return (
    <div className="login-page">
      <Link href="/" className="login-logo">
        <Logo />
      </Link>
      <div className="app-shell auth-card-wrap">
        <AuthForm />
      </div>
    </div>
  );
}
