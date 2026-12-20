import { useState } from 'react'
import { decide } from '../lib/verificationApi'
import { DECISION_TEXT, DecisionKind, DecisionRow, Tier, TIER_TEXT, TIER_WHO } from '../lib/verification'
import { btn } from '../ui'

const MORE_HINT = 'Tell the applicant exactly what to provide. They see this text and can then upload and hand over again.'

/** The tier, who decided, and the controls to approve, ask for documents or reject. An operator's own decision is final. */
export function DecisionPanel({ caseId, run, tier, reasons, decision, history, onDone }: {
  caseId: string; run: number; tier: Tier; reasons: string[]; decision?: DecisionRow; history: DecisionRow[]; onDone: () => void
}) {
  const [choice, setChoice] = useState<DecisionKind | null>(null)
  const [why, setWhy] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const final = decision && !decision.auto
  const submit = async () => {
    if (!choice) return
    setBusy(true); setErr('')
    try { await decide(caseId, run, choice, why); setChoice(null); setWhy(''); onDone() } catch (e) { setErr((e as Error).message) } finally { setBusy(false) }
  }
  return (
    <section className="mt-6 border border-gray-200">
      <div className="px-4 py-3 bg-[#F4F3F3] flex flex-wrap justify-between gap-2 items-center">
        <span className="text-sm"><b>{TIER_TEXT[tier]}.</b> <span className="text-[#191919]/70">{TIER_WHO[tier]}</span></span>
        {decision
          ? <span className="text-sm"><b>{DECISION_TEXT[decision.decision]}</b> by {decision.decided_by}{decision.auto && ' (automatic)'}</span>
          : <span className="text-sm text-amber-800">Waiting for an operator</span>}
      </div>
      <div className="p-4 text-sm">
        {reasons.length > 0 && <p className="text-xs text-[#191919]/60 mb-3">Why this tier: {reasons.join('; ')}.</p>}
        {history.map((d, i) => <p key={i} className="text-xs text-[#191919]/70">{new Date(d.created_at).toLocaleString('en-GB')} · {DECISION_TEXT[d.decision]} · {d.decided_by}{d.auto ? ' (automatic)' : ''} · {d.reason}</p>)}
        {final && <p className="mt-2 text-[#191919]/70">This decision is final.</p>}
        {!final && <div className="mt-3">
          <p className="text-[11px] uppercase tracking-widest text-[#191919]/50 mb-2">{decision ? 'Reopen this automatic decision' : 'Decide this application'}</p>
          <div className="flex flex-wrap gap-2">
            {(['approve', 'more', 'reject'] as const).map((k) => (
              <button key={k} onClick={() => setChoice(k)} className={`px-4 py-2 text-sm border ${choice === k ? 'bg-[#191919] text-white border-[#191919]' : 'border-gray-300 hover:bg-[#F4F3F3]'}`}>
                {k === 'approve' ? 'Approve' : k === 'more' ? 'Request more documents' : 'Reject'}
              </button>
            ))}
          </div>
          {choice && <div className="mt-3">
            <textarea value={why} onChange={(e) => setWhy(e.target.value)} rows={3} className="w-full border border-gray-300 p-2 text-sm"
              placeholder={choice === 'more' ? MORE_HINT : 'Reason (required, kept on record)'} />
            <p className="mt-1 text-xs text-[#191919]/60">The applicant will read this text exactly as you write it, in an email and on their status page. Do not put anything internal in it.</p>
            <button disabled={busy || !why.trim()} onClick={submit} className={`mt-2 px-4 py-2 text-sm ${btn} disabled:opacity-40`}>Confirm: {DECISION_TEXT[choice].toLowerCase()}</button>
          </div>}
          {err && <p className="mt-2 text-sm text-red-700">{err}</p>}
        </div>}
      </div>
    </section>
  )
}
