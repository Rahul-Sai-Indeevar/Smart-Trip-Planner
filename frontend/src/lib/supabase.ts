import { createClient, type SupabaseClient } from "@supabase/supabase-js";

const rawSupabaseUrl = (process.env.NEXT_PUBLIC_SUPABASE_URL || "").trim();
const rawSupabaseKey = (
  process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ||
  process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ||
  ""
).trim();

function looksConfigured(): boolean {
  if (!rawSupabaseUrl || !rawSupabaseKey) return false;
  if (rawSupabaseUrl.includes("your-project-ref")) return false;
  if (rawSupabaseKey.includes("your_publishable") || rawSupabaseKey.includes("your_")) {
    return false;
  }
  try {
    const url = new URL(rawSupabaseUrl);
    return url.protocol === "https:" || url.protocol === "http:";
  } catch {
    return false;
  }
}

export function isSupabaseConfigured(): boolean {
  return looksConfigured();
}

let browserClient: SupabaseClient | null | undefined;

export function getSupabaseBrowserClient(): SupabaseClient | null {
  if (typeof window === "undefined") return null;
  if (browserClient !== undefined) return browserClient;
  if (!looksConfigured()) {
    browserClient = null;
    return browserClient;
  }
  browserClient = createClient(rawSupabaseUrl, rawSupabaseKey, {
    auth: {
      persistSession: true,
      autoRefreshToken: true,
      detectSessionInUrl: true,
    },
  });
  return browserClient;
}
