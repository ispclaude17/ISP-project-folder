import { useEffect, useState } from 'react'
import { lettersCall, loadLetters } from '../lib/verificationApi'
import { DECISION_TEXT, LETTER_STATE_TEXT, LetterRow, wordingText } from '../lib/verification'

const STATE_CLASS: Record<string, string> = { sent: 'text-emerald-800', failed: 'text-red-700', sending: 'text-amber-800', waiting: 'text-amber-800', recorded: 'text-[#0E1B2C]/70' }

/** The emails the applicant has been sent about this application: to whom, when, what they say, and how sending went. */
export function LettersList({ caseId, refresh }: { caseId: string; refresh: number }) {
  const [letters, setLetters] = useState<LetterRow[] | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [tick, setTick] = useState(0)
  useEffect(() => { loadLetters(caseId).then(setLetters) }, [caseId, refresh, tick])
  const act = async (action: 'resend' | 'flush', body: Record<string, unknown> = {}) => {
    setBusy(true); setMsg('')
    try {
      const out = await lettersCall(action, body)
      setMsg(action === 'flush' ? `${out.picked_up} waiting email(s) picked up: ${out.sent} sent, ${out.failed} failed.` : 'Sent again.')
      setTick((t) => t + 1)
    } catch (e) { setMsg((e as Error).message) } finally { setBusy(false) }
  }
  if (!letters) return null
  const pending = letters.some((l) => l.status === 'waiting' || l.status === 'sending')
  return (
    <section className="mt-6 border border-gray-200">
      <div className="px-4 py-2 bg-[#ECE8DD] flex flex-wrap justify-between items-center gap-2">
        <p className="text-[10px] uppercase tracking-widest text-[#0E1B2C]/50">Emails to the applicant</p>
        {pending && <button disabled={busy} onClick={() => act('flush')} className="text-xs underline disabled:opacity-40">Send any waiting emails</button>}
      </div>
      {msg && <p className="px-4 py-2 text-xs text-[#0E1B2C]/70">{msg}</p>}
      {letters.length === 0 && <p className="px-4 py-3 text-sm text-[#0E1B2C]/60">No email has been written yet. One is written as soon as a decision is recorded.</p>}
      {letters.map((l) => (
        <div key={l.id} className="px-4 py-3 border-t border-gray-100 text-sm">
          <div className="flex flex-wrap justify-between gap-2">
            <button className="text-left font-medium underline" onClick={() => setOpen(open === l.id ? null : l.id)}>{l.subject}</button>
            <span className={`text-xs ${STATE_CLASS[l.status] ?? ''}`}>{LETTER_STATE_TEXT[l.status]}{l.status === 'failed' && l.last_error ? ` (${l.last_error}${l.attempts > 0 ? `, ${l.attempts} tries` : ""})` : ''}</span>
          </div>
          <p className="text-xs text-[#0E1B2C]/60 mt-1">
            {DECISION_TEXT[l.outcome]} · to {l.to_email} · written {new Date(l.created_at).toLocaleString('en-GB')}
            {l.sent_at ? ` · sent ${new Date(l.sent_at).toLocaleString('en-GB')}` : ''}{l.replaces ? ' · replaces an earlier email' : ''}
          </p>
          <p className="text-xs text-[#0E1B2C]/60">{wordingText(l)}</p>
          <button disabled={busy || l.status === 'sending'} onClick={() => act('resend', { letter_id: l.id })} className="mt-2 text-xs border border-gray-300 px-2 py-1 disabled:opacity-40">Send again</button>
          {open === l.id && <pre className="mt-3 whitespace-pre-wrap font-sans text-[13px] bg-[#ECE8DD] p-3">{l.body_text}</pre>}
        </div>
      ))}
    </section>
  )
}
