import { createClient } from "@supabase/supabase-js";

export const DEMO_MODE = process.env.NEXT_PUBLIC_DEMO_MODE === "1";

// Demo mode never calls Supabase, but the client still needs well-formed values.
const supabaseUrl = process.env.NEXT_PUBLIC_SUPABASE_URL || (DEMO_MODE ? "http://localhost" : "");
const supabasePublishableKey =
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY || (DEMO_MODE ? "demo" : "");

export const supabase = createClient(supabaseUrl, supabasePublishableKey);
