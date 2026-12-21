import { useEffect, useState } from 'react'
import type { Session } from '@supabase/supabase-js'
import { supabase } from './supabase'

export interface AuthUser { email: string }
export interface AuthResult { error?: string }

const PENDING = 'oc_login_pending'
const LANDING = '#/intake'

/** The only way in: Google. Accounts are created by Google sign-in; there are no passwords here. */
export async function signInWithGoogle(): Promise<AuthResult> {
  if (!supabase) return { error: 'Sign-in is not set up on this site yet.' }
  sessionStorage.setItem(PENDING, '1')
  const { error } = await supabase.auth.signInWithOAuth({
    provider: 'google',
    options: { redirectTo: window.location.origin + '/', queryParams: { prompt: 'select_account' } },
  })
  if (error) sessionStorage.removeItem(PENDING)
  return error ? { error: error.message } : {}
}

/** Only for `npm run dev:demo`, where a local stand-in replaces Google. Never available in a normal build. */
export const passwordLoginAllowed = import.meta.env.MODE === 'demo'
export async function signInWithPassword(email: string, password: string): Promise<AuthResult> {
  if (!passwordLoginAllowed || !supabase) return { error: 'Use Google to sign in.' }
  const { error } = await supabase.auth.signInWithPassword({ email: email.trim().toLowerCase(), password })
  if (!error) sessionStorage.setItem(PENDING, '1')
  return error ? { error: error.message } : {}
}

/** After signing in on the log-in page (or coming back from Google), go to the working page once. */
function landIfJustSignedIn() {
  if (!sessionStorage.getItem(PENDING)) return
  sessionStorage.removeItem(PENDING)
  window.location.hash = LANDING
}

export function signOut() {
  supabase?.auth.signOut()
}

export function useAuth(): AuthUser | null {
  const [user, setUser] = useState<AuthUser | null>(null)
  useEffect(() => {
    let unsub = () => {}
    if (supabase) {
      const handle = (s: Session | null, event?: string) => {
        setUser(s ? { email: s.user.email ?? '' } : null)
        if (event === 'SIGNED_IN' && s) landIfJustSignedIn()
      }
      supabase.auth.getSession().then(({ data }) => { if (data.session) handle(data.session) })
      const { data } = supabase.auth.onAuthStateChange((event, s) => handle(s, event))
      unsub = () => data.subscription.unsubscribe()
    }
    return () => unsub()
  }, [])
  return user
}
