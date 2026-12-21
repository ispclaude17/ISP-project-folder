import { useEffect, useState } from 'react'
import { AuthUser } from '../lib/auth'
import { authConfigured } from '../lib/supabase'
import * as api from '../lib/intakeApi'
import { btn, Banner, Card, Label, Page, PageHead } from '../ui'
import { LAST_CASE, OPEN_CASE } from './Status'

const field = 'w-full border border-gray-300 px-3 py-2 text-sm bg-white'

function Start({ onCreated }: { onCreated: (c: api.CaseRow) => void }) {
  const [type, setType] = useState('partnership')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [people, setPeople] = useState<api.Person[]>([{ name: '', role: 'partner' }])
  const [err, setErr] = useState('')
  const role = api.ROLES[type][0]
  const clean = people.map((p) => ({ name: p.name.trim(), role })).filter((p) => p.name)
  const go = async () => {
    setErr('')
    try { onCreated(await api.createCase(type, name.trim(), clean, email)) } catch (e) { setErr((e as Error).message) }
  }
  return (
    <Card>
      <Label>Start an application</Label>
      <div className="mt-4 grid gap-4 max-w-xl">
        <label className="text-sm">What kind of business is it?
          <select className={field} value={type} onChange={(e) => { setType(e.target.value); setPeople([{ name: '', role: '' }]) }}>
            {api.BUSINESS_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
        <label className="text-sm">Business name
          <input className={field} value={name} onChange={(e) => setName(e.target.value)} placeholder="Sharma Traders" />
        </label>
        <label className="text-sm">Contact email (required)
          <input className={field} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@yourbusiness.example" />
          {email.trim() !== '' && !api.isEmail(email) && <span className="block mt-1 text-xs text-red-700">That does not look like an email address.</span>}
        </label>
        <div className="text-sm">
          {role.charAt(0).toUpperCase() + role.slice(1)}s (as named on your documents)
          {people.map((p, i) => (
            <input key={i} className={`${field} mt-2`} value={p.name} placeholder="Full name" onChange={(e) => setPeople(people.map((q, j) => (j === i ? { ...q, name: e.target.value } : q)))} />
          ))}
          {type !== 'proprietorship' && type !== 'opc' && (
            <button className="mt-2 text-xs underline" onClick={() => setPeople([...people, { name: '', role }])}>+ add another {role}</button>
          )}
        </div>
        {err && <p className="text-sm text-red-700">{err}</p>}
        <button className={`px-5 py-2.5 ${btn} w-fit`} disabled={!name.trim() || clean.length === 0 || !api.isEmail(email)} onClick={go}>Start</button>
      </div>
    </Card>
  )
}

type Dropped = { id: number; file: File; state: 'reading' | 'placed' | 'unsorted' | 'not_needed' | 'error' | 'failed'; slot?: string; type?: string | null; suggested?: string | null; message?: string }

/** One place to drop every document. The agent sorts them; what it could not place is listed here to place by hand. */
function DropZone({ caseId, sum, onSummary, locked }: { caseId: string; sum: api.Summary; onSummary: (s: api.Summary) => void; locked: boolean }) {
  const [items, setItems] = useState<Dropped[]>([])
  const [over, setOver] = useState(false)
  const [choice, setChoice] = useState<Record<number, string>>({})
  const change = (id: number, patch: Partial<Dropped>) => setItems((list) => list.map((i) => (i.id === id ? { ...i, ...patch } : i)))

  const sortOne = async (d: Dropped) => {
    try {
      const r = await api.sortFile(caseId, d.file)
      onSummary(r as unknown as api.Summary)
      change(d.id, { state: r.outcome, slot: r.slot ?? undefined, type: r.document_type, suggested: r.suggested_person, message: r.error?.message })
      if (r.outcome === 'unsorted' && r.suggested_person && r.document_type) setChoice((c) => ({ ...c, [d.id]: `${r.document_type}|${r.suggested_person}` }))
    } catch (e) { change(d.id, { state: 'failed', message: (e as Error).message }) }
  }
  const add = async (files: FileList | File[]) => {
    const fresh: Dropped[] = Array.from(files).map((file, i) => ({ id: Date.now() + i, file, state: 'reading' }))
    setItems((list) => [...fresh, ...list])
    const queue = [...fresh]  // a few at a time, so each request stays short
    await Promise.all(Array.from({ length: 3 }, async () => { for (let d = queue.shift(); d; d = queue.shift()) await sortOne(d) }))
  }
  const place = async (d: Dropped, slot: string) => {
    change(d.id, { state: 'reading', message: undefined })
    try {
      const r = await api.uploadFile(caseId, slot, d.file)
      onSummary(r)
      change(d.id, r.error ? { state: 'unsorted', message: r.error.message } : { state: 'placed', slot })
    } catch (e) { change(d.id, { state: 'unsorted', message: (e as Error).message }) }
  }
  const slots = Object.entries(sum.slot_labels)
  const label = (slot?: string) => (slot ? sum.slot_labels[slot] ?? slot : '')

  return (
    <Card>
      <Label>Drop all your documents here</Label>
      <p className="mt-2 text-sm text-[#191919]/70">Upload everything together, in any order. We work out what each file is and file it for you. You can fix anything we got wrong below.</p>
      {!locked && (
        <label
          className={`mt-4 flex flex-col items-center justify-center border border-dashed px-4 py-8 text-sm text-center cursor-pointer ${over ? 'border-[#191919] bg-[#F4F3F3]' : 'border-gray-400'}`}
          onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
          onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files) }}
        >
          Drag your files here, or choose them
          <input type="file" multiple className="mt-3" accept="application/pdf,image/jpeg,image/png" onChange={(e) => { if (e.target.files) add(e.target.files); e.target.value = '' }} />
        </label>
      )}
      {items.length > 0 && (
        <ul className="mt-4 grid gap-3">
          {items.map((d) => (
            <li key={d.id} className="border border-gray-200 px-3 py-2 text-sm">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="font-mono text-xs break-all">{d.file.name}</span>
                <span className="text-xs">
                  {d.state === 'reading' && <span className="text-[#191919]/60">Reading…</span>}
                  {d.state === 'placed' && <span className="text-emerald-800">✓ Filed as {label(d.slot)}</span>}
                  {d.state === 'not_needed' && <span className="text-[#191919]/70">Not needed for this kind of business, so left out</span>}
                  {d.state === 'error' && <span className="text-red-800">Could not use this file</span>}
                  {d.state === 'failed' && <span className="text-red-800">Something went wrong</span>}
                  {d.state === 'unsorted' && <span className="text-amber-900">We could not place this one</span>}
                </span>
              </div>
              {(d.state === 'error' || d.state === 'failed') && d.message && <p className="mt-1 text-xs text-red-800">{d.message}</p>}
              {d.state === 'unsorted' && (
                <div className="mt-2">
                  <p className="text-xs text-[#191919]/70">{d.suggested ? `This looks like a document for ${d.suggested}, but the name is not spelled exactly as you listed it. Is it theirs?` : d.type ? 'We recognised the document but could not tell whose it is. Choose where it belongs.' : 'We could not tell what this is. If it is one of the documents below, choose it; otherwise try a clearer copy.'}</p>
                  {d.message && <p className="mt-1 text-xs text-red-800">{d.message}</p>}
                  <div className="mt-2 flex flex-wrap gap-2">
                    <select className={`${field} max-w-xs`} value={choice[d.id] ?? ''} onChange={(e) => setChoice({ ...choice, [d.id]: e.target.value })}>
                      <option value="">Choose a document…</option>
                      {slots.map(([slot, text]) => <option key={slot} value={slot}>{text}</option>)}
                    </select>
                    <button className={`px-4 py-1.5 text-sm ${btn}`} disabled={!choice[d.id] || locked} onClick={() => place(d, choice[d.id])}>Place it</button>
                  </div>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

function CaseView({ c, onBack }: { c: api.CaseRow; onBack: () => void }) {
  const [sum, setSum] = useState<api.Summary | null>(null)
  const [last, setLast] = useState<api.UploadResult | null>(null)
  const [busy, setBusy] = useState('')
  const [err, setErr] = useState('')
  const [na, setNa] = useState(c.not_applicable)
  const [done, setDone] = useState(false)
  const [pick, setPick] = useState<Record<string, string>>({})

  const refresh = () => api.status(c.id).then((s) => { setSum(s); setDone(s.status === 'handed_over') }).catch((e) => setErr(e.message))
  useEffect(() => { refresh() }, [c.id])
  useEffect(() => {  // after hand-over the decision can arrive at any moment (the agent's is immediate), so look again every few seconds
    if (!done || sum?.decision) return
    const t = setInterval(refresh, 4000)
    return () => clearInterval(t)
  }, [done, sum?.decision])

  const send = async (slot: string, file: File | undefined) => {
    if (!file) return
    setErr(''); setBusy(slot)
    try { const r = await api.uploadFile(c.id, slot, file); setLast(r); setSum(r) } catch (e) { setErr((e as Error).message) }
    setBusy('')
  }
  const declare = async (req: api.Requirement, reason: string) => {
    const list = na.filter((n) => n.requirement_id !== req.id).concat(reason ? [{ requirement_id: req.id, reason }] : [])
    try { await api.setNotApplicable(c.id, list); setNa(list); await refresh() } catch (e) { setErr((e as Error).message) }
  }
  const handOver = async () => {
    setErr('')
    try { const r = await api.submit(c.id); if (r.status === 'handed_over' || r.status === 'already_handed_over') { setDone(true); try { sessionStorage.setItem(LAST_CASE, c.id) } catch { /* the status page still opens */ } window.location.hash = '#/status' } else setSum(r) } catch (e) { setErr((e as Error).message) }
  }

  if (!sum) return <p className="text-sm text-[#191919]/60">{err || 'Loading…'}</p>
  return (
    <div className="grid gap-6">
      <div className="flex items-baseline justify-between">
        <div><Label>{api.BUSINESS_TYPES.find((t) => t[0] === c.business_type)?.[1]}</Label><h2 className="font-serif text-2xl">{c.business_name}</h2>{c.contact_email && <p className="text-xs text-[#191919]/60 mt-1">{c.contact_email}</p>}</div>
        <button className="text-sm underline" onClick={onBack}>All applications</button>
      </div>
      {err && <p className="text-sm text-red-700">{err}</p>}
      {sum.decision && (
        <div className={`border px-4 py-3 text-sm ${sum.decision.decision === 'approve' ? 'border-emerald-200 bg-emerald-50 text-emerald-900' : sum.decision.decision === 'reject' ? 'border-red-200 bg-red-50 text-red-900' : 'border-amber-200 bg-amber-50 text-amber-900'}`}>
          <b>{sum.decision.decision === 'approve' ? 'Your application is approved.' : sum.decision.decision === 'reject' ? 'Your application was not approved.' : 'We need more documents.'}</b>
          <span className="block mt-1">{sum.decision.reason}</span>
          {sum.decision.decision === 'more' && <span className="block mt-1">Upload what is asked below, then hand over again.</span>}
        </div>
      )}
      {last?.error && <div className="border border-red-200 bg-red-50 text-red-900 text-sm px-4 py-3"><span className="font-mono text-xs">{last.error.code}</span> {last.error.message}</div>}
      {last && last.status === 'already_uploaded' && <Banner>You already uploaded this exact file here, so nothing changed.</Banner>}
      {sum.flags.length > 0 && (
        <Card><Label>Please check</Label>
          <ul className="mt-2 text-sm list-disc ml-5 grid gap-1">{sum.flags.map((f, i) => <li key={i}>{f.text}</li>)}</ul>
        </Card>
      )}
      <DropZone caseId={c.id} sum={sum} onSummary={(s) => setSum(s)} locked={done} />
      <Label>Or add a specific document</Label>
      {sum.requirements.filter((r) => r.slots.length > 0 || r.id.endsWith(':people')).map((r) => {
        const met = r.status === 'met', waived = r.status === 'not_applicable'
        const slot = pick[r.id] ?? r.slots[0]
        const mine = na.find((n) => n.requirement_id === r.id)
        return (
          <Card key={r.id} className={met || waived ? 'bg-[#F4F3F3]' : ''}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] uppercase tracking-wider border border-gray-300 px-2 py-0.5">{r.tag === 'RBI' ? 'RBI requirement' : 'Bank practice'}</span>
              <span className="font-medium text-sm">{r.label}</span>
              <span className="text-xs text-[#191919]/60">{met ? '✓ received' : waived ? 'marked not applicable' : r.needs > 1 ? `need ${r.needs} of these` : 'missing'}</span>
            </div>
            {r.slots.length > 1 && (
              <select className={`${field} mt-3 max-w-sm`} value={slot} onChange={(e) => setPick({ ...pick, [r.id]: e.target.value })}>
                {r.slots.map((s) => <option key={s} value={s}>{sum.slot_labels[s]}</option>)}
              </select>
            )}
            {!done && slot && (
              <label className="mt-3 block text-sm">
                <input type="file" accept="application/pdf,image/jpeg,image/png" disabled={busy !== ''} onChange={(e) => { send(slot, e.target.files?.[0]); e.target.value = '' }} />
                {busy === slot && <span className="ml-2 text-[#191919]/60">Reading…</span>}
              </label>
            )}
            {!done && r.waivers.length > 0 && !met && (
              <label className="mt-3 block text-xs text-[#191919]/70">Does not apply?{' '}
                <select value={mine?.reason ?? ''} onChange={(e) => declare(r, e.target.value)} className="border border-gray-300 px-2 py-1">
                  <option value="">No, I will upload it</option>
                  {r.waivers.map((w) => <option key={w.code} value={w.code}>{w.text}</option>)}
                </select>
              </label>
            )}
          </Card>
        )
      })}
      {sum.refused_declarations.length > 0 && <Banner>One of your “does not apply” choices is not allowed for an RBI requirement, so that document is still needed.</Banner>}
      {done ? <Banner>{sum.decision ? 'Handed over.' : 'Handed over. Your application is being checked.'}</Banner> : (
        <div>
          <button className={`px-6 py-3 ${btn}`} onClick={handOver}>Submit for verification</button>
          {!sum.complete && <p className="mt-2 text-xs text-[#191919]/60">{sum.missing.length} item(s) still missing. We will list them if you submit now.</p>}
        </div>
      )}
    </div>
  )
}

export default function Intake({ user }: { user: AuthUser | null }) {
  const [cases, setCases] = useState<api.CaseRow[] | null>(null)
  const [open, setOpen] = useState<api.CaseRow | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    if (user && authConfigured && !open) {
      api.listCases().then((list) => {
        setCases(list)
        let want: string | null = null  // "Continue" on the status page asks for one application to be opened
        try { want = sessionStorage.getItem(OPEN_CASE); sessionStorage.removeItem(OPEN_CASE) } catch { /* open the list instead */ }
        const found = want ? list.find((c) => c.id === want) : undefined
        if (found) setOpen(found)
      }).catch((e) => setErr(e.message))
    }
  }, [user, open])

  return (
    <Page>
      <PageHead label="Document intake" title="Upload your documents" intro="Tell us about your business, then drop all your documents together. We sort them and tell you straight away what is missing or unclear." />
      <div className="grid gap-6">
        {!authConfigured && <Banner>This page needs the Supabase connection. Fill in <span className="font-mono">VITE_SUPABASE_URL</span> and <span className="font-mono">VITE_SUPABASE_ANON_KEY</span>.</Banner>}
        {authConfigured && !user && <Banner><a className="underline" href="#/login">Log in</a> to start. You will only ever see your own applications.</Banner>}
        {err && <p className="text-sm text-red-700">{err}</p>}
        {user && authConfigured && (open ? <CaseView c={open} onBack={() => setOpen(null)} /> : (
          <>
            {cases && cases.length > 0 && (
              <Card><Label>Your applications</Label>
                <ul className="mt-3 grid gap-2">{cases.map((c) => (
                  <li key={c.id}><button className="underline text-sm" onClick={() => setOpen(c)}>{c.business_name}</button> <span className="text-xs text-[#191919]/60">{c.business_type.replace('_', ' ')}</span></li>
                ))}</ul>
              </Card>
            )}
            <Start onCreated={setOpen} />
          </>
        ))}
      </div>
    </Page>
  )
}
