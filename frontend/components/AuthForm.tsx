"use client";

import { useState } from "react";
import { supabase } from "@/lib/supabaseClient";

export function AuthForm() {
  const [mode, setMode] = useState<"sign-in" | "sign-up">("sign-up");
  const [schoolName, setSchoolName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setIsSubmitting(true);
    try {
      if (mode === "sign-up") {
        const { error, data } = await supabase.auth.signUp({
          email,
          password,
          options: { data: { school_name: schoolName } },
        });
        if (error) throw error;
        if (!data.session) {
          setNotice("Check your email to confirm your account before signing in.");
        }
      } else {
        const { error } = await supabase.auth.signInWithPassword({ email, password });
        if (error) throw error;
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="auth-card">
      <h2>{mode === "sign-up" ? "Register your school" : "Welcome back"}</h2>
      <p className="hero-sub">
        {mode === "sign-up"
          ? "One account per school. Every class, room, and schedule you create stays private to your account."
          : "Sign in to see your timetable and talk to your scheduling assistant."}
      </p>

      <form onSubmit={handleSubmit}>
        {mode === "sign-up" && (
          <div className="field">
            <label htmlFor="school-name">School name</label>
            <input
              id="school-name"
              placeholder="Lincoln High School"
              value={schoolName}
              onChange={(e) => setSchoolName(e.target.value)}
              required
            />
          </div>
        )}
        <div className="field">
          <label htmlFor="email">Email</label>
          <input
            id="email"
            type="email"
            placeholder="you@school.edu"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            placeholder="At least 6 characters"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={6}
          />
        </div>

        {error && <p className="form-error">{error}</p>}
        {notice && <p className="form-error" style={{ color: "var(--color-accent-sage)" }}>{notice}</p>}

        <div style={{ marginTop: "24px" }}>
          <button type="submit" className="btn btn-primary btn-block" disabled={isSubmitting}>
            {isSubmitting ? "Please wait..." : mode === "sign-up" ? "Create school account" : "Sign in"}
          </button>
        </div>
      </form>

      <div className="form-switch">
        <button type="button" onClick={() => setMode(mode === "sign-up" ? "sign-in" : "sign-up")}>
          {mode === "sign-up" ? "Already have an account? Sign in" : "New school? Register"}
        </button>
      </div>
    </div>
  );
}
