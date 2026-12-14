import { createClient } from '@supabase/supabase-js'

import { env } from '@/lib/env'

// Browser client: anon key only. The service-role key never reaches the frontend.
export const supabase = createClient(env.supabaseUrl, env.supabaseAnonKey, {
  auth: { persistSession: true, autoRefreshToken: true },
})

export async function getAccessToken(): Promise<string | null> {
  const { data } = await supabase.auth.getSession()
  return data.session?.access_token ?? null
}
