import { useEffect, useState } from 'react'
import { loadRules, Replay, riskOf, RuleRow, rulesCall, VersionRow } from '../lib/rulesApi'
import { btn } from '../ui'

const SCOPE = (r: RuleRow) => `${r.field_kind === 'either' ? 'names and addresses' : r.field_kind + 's'}${r.business_type ? `, ${r.business_type.replace('_', ' ')} only` : ', any business type'}`
const RISK_CLASS = { low: 'bg-emerald-50 text-emerald-800', medium: 'bg-amber-50 text-amber-800', high: 'bg-red-50 text-red-800' }

/** Suggestions inbox, review with replay, and the approved rule library. Writes go through the staff-only rules API. */
export function RuleScreens() {
  const [data, setData] = useState<{ rules: RuleRow[]; versions: VersionRow[] } | null>(null)
  const [open, setOpen] = useState<string | null>(null)
  const [replay, setReplay] = useState<Replay | null>(null)
  const [why, setWhy] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const [offWhy, setOffWhy] = useState<Record<string, string>>({})
  const reload = () => loadRules().then(setData).catch((e) => setMsg(e.message))
  useEffect(() => { reload() }, [])
  const [rechecked, setRechecked] = useState('')

  // The server stops before its time limit and says how many are left, so ask until there are none.
  const recheck = async () => {
    setRechecked('Re-checking waiting applications…')
    const approved: string[] = []
    let out = { checked: 0, approved: [] as string[], left: 0 }, checked = 0
    do {
      out = await rulesCall<typeof out>('recheck')
      checked += out.checked
      approved.push(...out.approved)
    } while (out.left > 0 && out.checked > 0)
    setRechecked(`${checked} waiting application${checked === 1 ? '' : 's'} re-checked, ${approved.length} approved${approved.length ? `: ${approved.join(', ')}` : ''}.${out.left ? ` ${out.left} still to check.` : ''}`)
  }
  const recheckNow = async () => {
    setBusy(true); setMsg('')
    try { await recheck() } catch (e) { setRechecked(''); setMsg((e as Error).message) } finally { setBusy(false) }
  }

  const act = async (action: string, body: Record<string, unknown> = {}) => {
    setBusy(true); setMsg('')
    try { await rulesCall(action, body); setOpen(null); setReplay(null); setWhy(''); await reload(); if (action === 'approve') await recheck() } catch (e) { setMsg((e as Error).message) } finally { setBusy(false) }
  }
  const review = async (r: RuleRow) => {
    setOpen(r.id); setReplay(null); setMsg('')
    try { setReplay(await rulesCall<Replay>('preview', { rule_id: r.id })) } catch (e) { setMsg((e as Error).message) }
  }
  if (!data) return <p className="text-sm text-[#191919]/60">{msg || 'Loading…'}</p>
  const pending = data.rules.filter((r) => r.status === 'pending')
  const library = data.rules.filter((r) => r.status === 'approved' || r.status === 'off')
  const sel = data.rules.find((r) => r.id === open)

  return (
    <div className="space-y-10">
      {msg && <p className="text-sm text-red-700">{msg}</p>}
      {rechecked && <p className="text-sm text-emerald-800">{rechecked}</p>}
      <section>
        <div className="flex justify-between items-end mb-2">
          <h2 className="font-serif text-2xl tracking-tight">Suggestions inbox</h2>
          <button disabled={busy} onClick={() => act('suggest')} className={`px-4 py-2 text-sm ${btn}`}>Look for new suggestions</button>
        </div>
        <p className="text-sm text-[#191919]/60 mb-3">A suggestion appears when the same fragment pair caused a review in 3 different cases. It is not a rule until a person approves it.</p>
        {pending.length === 0 && <p className="text-sm text-[#191919]/50">Nothing waiting.</p>}
        {pending.map((r) => (
          <button key={r.id} onClick={() => review(r)} className={`w-full text-left border px-4 py-3 mb-2 flex justify-between gap-3 hover:bg-[#F4F3F3] ${open === r.id ? 'border-[#191919]' : 'border-gray-200'}`}>
            <span><span className="font-mono text-[13px]">{r.id}</span> <b className="font-mono">{r.find_text}</b> = <b className="font-mono">{r.replace_text}</b>
              <span className="block text-xs text-[#191919]/60">{r.type.replace('_', ' ')} · {SCOPE(r)} · seen in {r.cases} cases</span></span>
            <span className={`text-[11px] px-2 py-0.5 h-fit ${RISK_CLASS[riskOf(r)]}`}>{riskOf(r)} risk</span>
          </button>
        ))}
      </section>

      {sel && <section className="border border-gray-200 p-5">
        <h2 className="font-serif text-2xl tracking-tight">Review {sel.id}</h2>
        <p className="text-sm mt-1"><b className="font-mono">{sel.find_text}</b> = <b className="font-mono">{sel.replace_text}</b> · {SCOPE(sel)} · {riskOf(sel)} risk</p>
        {!replay && <p className="text-sm text-[#191919]/60 mt-3">Replaying over stored Runs…</p>}
        {replay && <div className="mt-3 text-sm">
          <p><b>{replay.moved.length}</b> stored check{replay.moved.length === 1 ? '' : 's'} would move from needs review to verified.
            {' '}<b>{replay.other_changes.length}</b> would change in any other way. Planted mismatches still caught: <b>{replay.planted_caught} of {replay.planted_total}</b>.</p>
          {replay.moved.slice(0, 8).map((m, i) => <p key={i} className="text-xs font-mono text-[#191919]/60">{m.check_id} · {m.run_id.slice(0, 8)}: {m.before} → {m.after}</p>)}
          {replay.blocked && <p className="mt-2 text-red-700">Approval is blocked. {replay.reasons.join(' ')}</p>}
        </div>}
        <textarea value={why} onChange={(e) => setWhy(e.target.value)} placeholder="Reason (required)" className="mt-4 w-full border border-gray-300 p-2 text-sm" rows={2} />
        <div className="mt-3 flex flex-wrap gap-2">
          <button disabled={busy || !why.trim() || !replay || replay.blocked} onClick={() => act('approve', { rule_id: sel.id, why })} className={`px-4 py-2 text-sm ${btn} disabled:opacity-40`}>Approve</button>
          <button disabled={busy || !why.trim()} onClick={() => act('reject', { rule_id: sel.id, why })} className="px-4 py-2 text-sm border border-gray-300 disabled:opacity-40">Reject</button>
          <select disabled={busy} defaultValue="" onChange={(e) => e.target.value && why.trim() ? act('edit', { rule_id: sel.id, why, field_kind: e.target.value, business_type: sel.business_type }) : setMsg('Write a reason first, then change the scope.')} className="border border-gray-300 px-2 py-2 text-sm">
            <option value="">Change scope…</option><option value="name">Names only</option><option value="address">Addresses only</option><option value="either">Names and addresses</option>
          </select>
        </div>
      </section>}

      <section>
        <div className="flex justify-between items-end mb-2">
          <h2 className="font-serif text-2xl tracking-tight">Approved rule library</h2>
          {library.some((r) => r.status === 'approved') && <button disabled={busy} onClick={recheckNow} className="px-4 py-2 text-sm border border-gray-300 disabled:opacity-40">Re-check waiting applications</button>}
        </div>
        <p className="text-sm text-[#191919]/60 mb-3">An approved rule is applied only by code, only to name and address comparison. Approving one re-checks waiting applications and approves those that are now clean. Switching one off affects later checks only; old results never change.</p>
        {library.length === 0 && <p className="text-sm text-[#191919]/50">No approved rules yet.</p>}
        {library.map((r) => (
          <div key={r.id} className="border border-gray-200 px-4 py-3 mb-2 flex justify-between gap-3 items-center">
            <span><span className="font-mono text-[13px]">{r.id}</span> <b className="font-mono">{r.find_text}</b> = <b className="font-mono">{r.replace_text}</b>
              <span className="block text-xs text-[#191919]/60">{r.type.replace('_', ' ')} · {SCOPE(r)} · approved by {r.approver} · {r.status === 'off' ? 'switched off' : 'on'}</span></span>
            {r.status === 'approved' && <span className="flex gap-2 items-center">
              <input value={offWhy[r.id] ?? ''} onChange={(e) => setOffWhy({ ...offWhy, [r.id]: e.target.value })} placeholder="Reason to switch off" className="border border-gray-300 px-2 py-1.5 text-sm" />
              <button disabled={busy || !(offWhy[r.id] ?? '').trim()} onClick={() => act('switch_off', { rule_id: r.id, why: offWhy[r.id] })} className="px-3 py-1.5 text-sm border border-gray-300 disabled:opacity-40">Switch off</button></span>}
          </div>
        ))}
        {library.length > 0 && <div className="mt-6">
          <p className="text-[10px] uppercase tracking-widest text-[#191919]/50 mb-1">Rule set versions</p>
          {data.versions.map((v) => <p key={v.number} className="text-xs text-[#191919]/70">v{v.number} · {v.action.replace('_', ' ')} {v.rule_id} · {v.who} · {new Date(v.at).toLocaleString('en-GB')} · {v.why}</p>)}
        </div>}
      </section>
    </div>
  )
}
