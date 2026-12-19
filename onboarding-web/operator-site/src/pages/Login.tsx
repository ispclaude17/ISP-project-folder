import { FormEvent, useState } from 'react'
import BoomerangVideoBg from '../BoomerangVideoBg'
import { AuthUser, signIn, signUp } from '../lib/auth'
import { btn, Label } from '../ui'
import { STAFF_EMAILS } from '../staff'

export default function Login({ user }: { user: AuthUser | null }) {
  const [mode, setMode] = useState<'in' | 'up'>('in')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true); setMsg('')
    const r = mode === 'in' ? await signIn(email, password) : await signUp(email, password)
    setBusy(false)
    if (r.error) return setMsg(r.error)
    if (r.notice) return setMsg(r.notice)
    window.location.hash = '#/try'
  }
  const field = 'w-full border border-gray-200 bg-white px-3 py-2.5 text-sm focus:outline-none focus:border-[#191919]'

  return (
    <section className="relative flex items-center justify-center overflow-hidden min-h-screen px-4">
      <BoomerangVideoBg />
      <div className="relative z-10 w-full max-w-sm bg-white/90 backdrop-blur-sm border border-gray-200 shadow-sm p-6 sm:p-8">
        <Label>{mode === 'in' ? 'Log in' : 'Create account'}</Label>
        <h1 className="mt-3 font-serif text-3xl tracking-tight leading-tight">{user ? 'You are logged in' : mode === 'in' ? 'Welcome back' : 'Get started'}</h1>
        {user ? (
          <p className="mt-4 text-sm text-[#191919]/70">Signed in as {user.email}. <a className="underline" href="#/try">Continue</a>.</p>
        ) : (
          <form onSubmit={submit} className="mt-5 grid gap-3">
            <input className={field} type="email" required placeholder="Email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
            <input className={field} type="password" required minLength={6} placeholder="Password (6+ characters)" autoComplete={mode === 'in' ? 'current-password' : 'new-password'} value={password} onChange={(e) => setPassword(e.target.value)} />
            <button className={`py-3 ${btn}`} disabled={busy}>{busy ? 'Please wait...' : mode === 'in' ? 'Log in' : 'Create account'}</button>
            {msg && <p className="text-sm text-red-700">{msg}</p>}
            <button type="button" className="text-sm text-[#191919]/60 hover:text-[#191919] transition-colors duration-200" onClick={() => { setMode(mode === 'in' ? 'up' : 'in'); setMsg('') }}>
              {mode === 'in' ? 'New here? Create an account' : 'Have an account? Log in'}
            </button>
          </form>
        )}
        <p className="mt-5 text-xs text-[#191919]/40">Operator access is limited to authorised staff.{STAFF_EMAILS.length === 0 && ' No staff emails have been added yet.'}</p>
      </div>
    </section>
  )
}
