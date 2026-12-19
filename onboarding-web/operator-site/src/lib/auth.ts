import { useEffect, useState } from 'react'
import { supabase } from './supabase'

export interface AuthUser { email: string }
export interface AuthResult { error?: string; notice?: string }

import { SITE } from '../site'
import { isStaff } from '../staff'
const NOT_STAFF = 'This email is not authorised for operator access. Ask your administrator to add it.'
const USERS = `oc_${SITE}_users`
const SESSION = `oc_${SITE}_session`
const listeners = new Set<() => void>()
const emit = () => listeners.forEach((f) => f())

async function hash(s: string): Promise<string> {
  if (globalThis.crypto?.subtle) {
    const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode('oc:' + s))
    return Array.from(new Uint8Array(b)).map((x) => x.toString(16).padStart(2, '0')).join('')
  }
  return btoa('oc:' + s)
}
const users = (): Record<string, string> => JSON.parse(localStorage.getItem(USERS) || '{}')

export async function signUp(email: string, password: string): Promise<AuthResult> {
  email = email.trim().toLowerCase()
  if (!isStaff(email)) return { error: NOT_STAFF }
  if (supabase) {
    const { data, error } = await supabase.auth.signUp({ email, password })
    if (error) return { error: error.message }
    return data.session ? {} : { notice: 'Check your email to confirm your account, then log in.' }
  }
  const u = users()
  if (u[email]) return { error: 'An account with this email already exists. Log in instead.' }
  u[email] = await hash(password)
  localStorage.setItem(USERS, JSON.stringify(u))
  localStorage.setItem(SESSION, email)
  emit()
  return {}
}

export async function signIn(email: string, password: string): Promise<AuthResult> {
  email = email.trim().toLowerCase()
  if (!isStaff(email)) return { error: NOT_STAFF }
  if (supabase) {
    const { error } = await supabase.auth.signInWithPassword({ email, password })
    return error ? { error: error.message } : {}
  }
  const stored = users()[email]
  if (!stored || stored !== (await hash(password))) return { error: 'Incorrect email or password.' }
  localStorage.setItem(SESSION, email)
  emit()
  return {}
}

export function signOut() {
  if (supabase) supabase.auth.signOut()
  localStorage.removeItem(SESSION)
  emit()
}

export function useAuth(): AuthUser | null {
  const read = (): AuthUser | null => {
    const e = localStorage.getItem(SESSION)
    return e && isStaff(e) ? { email: e } : null
  }
  const [user, setUser] = useState<AuthUser | null>(read)
  useEffect(() => {
    const on = () => setUser(read())
    listeners.add(on)
    let unsub = () => {}
    if (supabase) {
      supabase.auth.getSession().then(({ data }) => { const e = data.session?.user.email ?? ''; if (data.session && isStaff(e)) setUser({ email: e }); else if (data.session) supabase!.auth.signOut() })
      const { data } = supabase.auth.onAuthStateChange((_e, s) => { const e = s?.user.email ?? ''; if (s && !isStaff(e)) { supabase!.auth.signOut(); setUser(null) } else setUser(s ? { email: e } : null) })
      unsub = () => data.subscription.unsubscribe()
    }
    return () => { listeners.delete(on); unsub() }
  }, [])
  return user
}
