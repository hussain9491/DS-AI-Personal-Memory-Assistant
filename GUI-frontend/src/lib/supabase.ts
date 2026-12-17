import { createClient, SupabaseClient } from "@supabase/supabase-js"

const supabaseUrl = import.meta.env.VITE_SUPABASE_URL
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY

if (!supabaseUrl || !supabaseAnonKey) {
  // Don't throw at import time; allow the app to render in dev without Supabase
  // configured. The API calls will fail gracefully if the key is missing.
  console.warn("VITE_SUPABASE_URL or VITE_SUPABASE_ANON_KEY is not set")
}

export const supabase: SupabaseClient = createClient(
  supabaseUrl ?? "",
  supabaseAnonKey ?? ""
)

export type User = {
  id: string
  email: string | null
}

export type AuthState = {
  user: User | null
  loading: boolean
  authenticated: boolean
}
