import { FormEvent, useEffect, useState } from 'react'
import BoomerangVideoBg from '../BoomerangVideoBg'
import { DENIED, AuthUser, passwordLoginAllowed, signInWithGoogle, signInWithPassword } from '../lib/auth'
import { STAFF_EMAILS } from '../staff'
import { btn, Label } from '../ui'

const GOOGLE_G = (
  <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true">
    <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.9 2.4 30.4 0 24 0 14.6 0 6.5 5.4 2.6 13.2l7.9 6.1C12.4 13.5 17.7 9.5 24 9.5z"/>
    <path fill="#4285F4" d="M46.5 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.7c-.6 3-2.2 5.5-4.7 7.2l7.3 5.7c4.3-4 6.8-9.9 6.8-17.4z"/>
    <path fill="#FBBC05" d="M10.5 28.7A14.5 14.5 0 0 1 9.5 24c0-1.6.3-3.2.8-4.7l-7.9-6.1A24 24 0 0 0 0 24c0 3.9.9 7.5 2.6 10.8l7.9-6.1z"/>
    <path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.3-5.7c-2 1.4-4.6 2.2-8.6 2.2-6.3 0-11.6-4-13.5-9.8l-7.9 6.1C6.5 42.6 14.6 48 24 48z"/>
  </svg>
)

export default function Login({ user }: { user: AuthUser | null }) {
  const [msg, setMsg] = useState(sessionStorage.getItem(DENIED) ? 'This Google account is not authorised for operator access. Ask your administrator to add it.' : '')
  const [busy, setBusy] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  useEffect(() => { sessionStorage.removeItem(DENIED) }, [])
  const google = async () => {
    setBusy(true); setMsg('')
    const r = await signInWithGoogle()  // on success the browser leaves for Google
    if (r.error) { setBusy(false); setMsg(r.error) }
  }
  const demoSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true); setMsg('')
    const r = await signInWithPassword(email, password)
    setBusy(false)
    if (r.error) return setMsg(r.error)
    window.location.hash = '#/try'
  }
  const field = 'w-full border border-gray-200 bg-white px-3 py-2.5 text-sm focus:outline-none focus:border-[#191919]'

  return (
    <section className="relative flex items-center justify-center overflow-hidden min-h-screen px-4">
      <BoomerangVideoBg />
      <div className="relative z-10 w-full max-w-sm bg-white/90 backdrop-blur-sm border border-gray-200 shadow-sm p-6 sm:p-8">
        <Label>Log in</Label>
        <h1 className="mt-3 font-serif text-3xl tracking-tight leading-tight">{user ? 'You are logged in' : 'Operators log in with Google'}</h1>
        {user ? (
          <p className="mt-4 text-sm text-[#191919]/70">Signed in as {user.email}. <a className="underline" href="#/try">Continue</a>.</p>
        ) : (
          <div className="mt-5 grid gap-3">
            <button type="button" onClick={google} disabled={busy} className="flex items-center justify-center gap-3 border border-gray-300 bg-white py-3 text-sm font-medium hover:bg-[#F4F3F3] transition-colors duration-200 disabled:opacity-60">
              {GOOGLE_G}{busy ? 'Please wait...' : 'Continue with Google'}
            </button>
            {passwordLoginAllowed && (
              <form onSubmit={demoSubmit} className="grid gap-3 border-t border-gray-200 pt-3">
                <p className="text-xs text-[#191919]/50">Local demo only: the stand-in has no Google.</p>
                <input className={field} type="email" required placeholder="Email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
                <input className={field} type="password" required placeholder="Password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
                <button className={`py-3 ${btn}`} disabled={busy}>Log in</button>
              </form>
            )}
            {msg && <p className="text-sm text-red-700">{msg}</p>}
          </div>
        )}
        <p className="mt-5 text-xs text-[#191919]/40">Operator access is limited to authorised staff.{STAFF_EMAILS.length === 0 && ' No staff emails have been added yet.'}</p>
      </div>
    </section>
  )
}
