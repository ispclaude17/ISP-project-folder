import { useEffect, useState } from 'react'
import { AuthUser } from '../lib/auth'
import { authConfigured } from '../lib/supabase'
import * as api from '../lib/intakeApi'
import { btn, Card, Label, Page, PageHead } from '../ui'

export const LAST_CASE = 'oc_status_case'  // set after a hand-over, so this page opens on that application
export const OPEN_CASE = 'oc_open_case'  // set by "Continue", so the Apply page opens that application

type Row = { c: api.CaseRow; s: api.Summary | null; mail: api.LetterNote[] }

const STEPS = ['Documents', 'Checks', 'Decision']

function stage(s: api.Summary | null): { step: number; title: string; tone: string; text: string } {
  const d = s?.decision
  if (d?.decision === 'approve') return { step: 3, title: 'Approved', tone: 'border-emerald-200 bg-emerald-50 text-emerald-900', text: d.reason }
  if (d?.decision === 'reject') return { step: 3, title: 'Not approved', tone: 'border-red-200 bg-red-50 text-red-900', text: d.reason }
  if (d?.decision === 'more') return { step: 1, title: 'We need more documents', tone: 'border-amber-200 bg-amber-50 text-amber-900', text: d.reason }
  if (s?.status === 'handed_over') return { step: 2, title: 'Being checked', tone: 'border-gray-200 bg-[#F4F3F3] text-[#191919]/80', text: 'Your documents were handed over. We are checking them now; this page updates by itself.' }
  return { step: 1, title: 'Not yet submitted', tone: 'border-gray-200 bg-[#F4F3F3] text-[#191919]/80', text: s && !s.complete ? `${s.missing.length} document(s) still missing.` : 'Your documents are ready to submit.' }
}

function Progress({ step }: { step: number }) {
  return (
    <ol className="mt-4 flex gap-2 text-xs">
      {STEPS.map((l, i) => (
        <li key={l} className={`flex-1 border-t-2 pt-2 ${i + 1 < step ? 'border-[#191919] text-[#191919]' : i + 1 === step ? 'border-[#191919] font-medium' : 'border-gray-200 text-[#191919]/40'}`}>{i + 1}. {l}</li>
      ))}
    </ol>
  )
}

/** Where an applicant follows each of their applications: submitted, being checked, and the decision. */
export default function Status({ user }: { user: AuthUser | null }) {
  const [rows, setRows] = useState<Row[] | null>(null)
  const [err, setErr] = useState('')
  const [focus] = useState(() => { try { return sessionStorage.getItem(LAST_CASE) } catch { return null } })

  const load = async () => {
    try {
      const cases = await api.listCases()
      setRows(await Promise.all(cases.map(async (c) => ({ c, s: await api.status(c.id).catch(() => null), mail: await api.sentLetters(c.id).catch(() => []) }))))
    } catch (e) { setErr((e as Error).message) }
  }
  useEffect(() => { if (user && authConfigured) load() }, [user])
  const waiting = rows?.some((r) => r.s?.status === 'handed_over' && !r.s.decision)
  useEffect(() => {  // a decision can arrive at any moment, so look again every few seconds while one is pending
    if (!waiting) return
    const t = setInterval(load, 4000)
    return () => clearInterval(t)
  }, [waiting])

  const cont = (id: string) => { try { sessionStorage.setItem(OPEN_CASE, id) } catch { /* the page still opens */ } window.location.hash = '#/intake' }
  const ordered = rows ? [...rows].sort((a, b) => Number(b.c.id === focus) - Number(a.c.id === focus)) : null

  return (
    <Page>
      <PageHead label="Application status" title="Where your application stands" intro="Follow each application from submission to a decision. If we need something more from you, it is listed here." />
      <div className="grid gap-6">
        {authConfigured && !user && <Card><a className="underline" href="#/login">Log in</a> to see your applications.</Card>}
        {err && <p className="text-sm text-red-700">{err}</p>}
        {user && !ordered && !err && <p className="text-sm text-[#191919]/60">Loading…</p>}
        {ordered && ordered.length === 0 && <Card>You have no applications yet. <a className="underline" href="#/intake">Start one</a>.</Card>}
        {ordered?.map(({ c, s, mail }) => {
          const st = stage(s)
          const open = !s || s.status !== 'handed_over'
          return (
            <Card key={c.id} className={c.id === focus ? 'ring-1 ring-[#191919]' : ''}>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <div><Label>{api.BUSINESS_TYPES.find((t) => t[0] === c.business_type)?.[1]}{s?.run && s.run > 1 ? ` · round ${s.run}` : ''}</Label><h2 className="font-serif text-2xl">{c.business_name}</h2>{c.contact_email && <p className="text-xs text-[#191919]/60 mt-1">{c.contact_email}</p>}</div>
                {c.id === focus && <span className="text-[11px] uppercase tracking-wider border border-gray-300 px-2 py-0.5">Just submitted</span>}
              </div>
              <Progress step={st.step} />
              <div className={`mt-4 border px-4 py-3 text-sm ${st.tone}`}><b>{st.title}</b><span className="block mt-1">{st.text}</span></div>
              {mail[0]?.sent_at && <p className="mt-3 text-xs text-[#191919]/60">We emailed you about this on {new Date(mail[0].sent_at).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}.</p>}
              {open && <button className={`mt-4 px-5 py-2.5 ${btn}`} onClick={() => cont(c.id)}>{s?.decision?.decision === 'more' ? 'Upload the documents' : 'Continue your application'}</button>}
            </Card>
          )
        })}
      </div>
    </Page>
  )
}
