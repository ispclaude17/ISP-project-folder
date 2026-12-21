import { createClient } from '@supabase/supabase-js'

const url = import.meta.env.VITE_SUPABASE_URL as string | undefined
const key = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined

export const authConfigured = Boolean(url && key)
// PKCE: after Google, the browser comes back with ?code=... in the query string, which does not clash with our #/ routes.
export const supabase = authConfigured ? createClient(url!, key!, { auth: { flowType: 'pkce' } }) : null
