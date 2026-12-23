import { useState } from 'react'
import { Pill } from './Pill'
import { Check, Col, colLabel, columnsOf, counts, gradeOf } from '../lib/verification'

const words = (s: string) => s.split(/\s+/)
function Diff({ a, b }: { a: string; b: string }) {
  const other = new Set(words(b.toLowerCase()))
  return <>{words(a).map((w, i) => <span key={i} className={other.has(w.toLowerCase()) ? '' : 'bg-red-200 px-0.5'}>{w} </span>)}</>
}

/** The Verification result of one run, browsed by document or register. Read-only. */
export function VerificationEvidence({ checks }: { checks: Check[] }) {
  const rail = columnsOf(checks).map((c) => {
    const items = checks.filter((k) => k.values[c.key] !== undefined)
    return { ...c, items, bad: items.filter((k) => gradeOf(k.status) === 'failed').length, rev: items.filter((k) => gradeOf(k.status) === 'review').length }
  })
  const first = rail.find((r) => r.bad > 0) ?? rail[0]
  const [col, setCol] = useState<Col>(first?.key ?? '')
  const cur = rail.find((r) => r.key === col) ?? first
  const n = counts(checks)
  const alone = checks.filter((k) => Object.keys(k.values).length === 0)  // nothing was compared, so no document or register lists it
  return (
    <div>
      {!cur && <p className="text-sm text-[#0E1B2C]/60">This run has no values to show.</p>}
      <p className="text-sm text-[#0E1B2C]/70 flex flex-wrap gap-x-6 gap-y-1">
        <span><b className="text-red-700">{n.failed}</b> failed</span><span><b className="text-amber-700">{n.review}</b> need review</span>
        <span><b className="text-gray-500">{n.grey}</b> not checked</span><span><b className="text-emerald-700">{n.verified}</b> verified</span>
      </p>
      {cur && <div className="mt-4 flex flex-col sm:flex-row border border-gray-200">
        <nav className="sm:w-60 shrink-0 sm:border-r border-gray-200 p-4">
          {(['document', 'source'] as const).map((kind) => (
            <div key={kind} className="mb-4 last:mb-0">
              <p className="text-[10px] uppercase tracking-widest text-[#0E1B2C]/40 mb-1">{kind === 'document' ? 'Uploaded documents' : 'Registers'}</p>
              {rail.filter((r) => r.kind === kind).map((r) => (
                <button key={r.key} onClick={() => setCol(r.key)} className={`w-full text-left text-sm px-2 py-1.5 flex justify-between ${col === r.key ? 'bg-[#0E1B2C] text-white' : 'hover:bg-gray-100'}`}>
                  <span>{r.label}</span>
                  <span className="flex gap-1 text-[10px]">{r.bad > 0 && <b className="bg-red-500 text-white px-1">{r.bad}</b>}{r.rev > 0 && <b className="bg-amber-400 text-black px-1">{r.rev}</b>}</span>
                </button>
              ))}
            </div>
          ))}
        </nav>
        <section className="flex-1 min-w-0 p-4 sm:p-6">
          <h3 className="font-serif text-2xl tracking-tight">{cur.label}</h3>
          <p className="text-sm text-[#0E1B2C]/60 mb-4">{cur.items.length} check{cur.items.length === 1 ? '' : 's'} use this {cur.kind}. Red words are where it differs from what it was compared with.</p>
          {cur.items.length === 0 && <p className="text-sm text-[#0E1B2C]/50">No check used this {cur.kind}.</p>}
          {cur.items.map((c) => {
            const others = Object.entries(c.values).filter(([k]) => k !== col)
            const mine = c.values[col]!
            return (
              <div key={c.id} className="border border-gray-200 mb-4">
                <div className="flex justify-between items-center gap-2 px-4 py-2 bg-[#ECE8DD]">
                  <span className="text-sm font-medium">{c.label} <span className="text-[10px] uppercase tracking-wider text-[#0E1B2C]/40 ml-1">{c.tag === 'RBI' ? 'RBI' : 'bank'}</span></span>
                  <Pill s={c.status} rule={c.rule?.id} />
                </div>
                <div className="grid sm:grid-cols-2">
                  <div className="p-4 border-b sm:border-b-0 sm:border-r border-gray-200">
                    <p className="text-[10px] uppercase tracking-widest text-[#0E1B2C]/50">On this {cur.kind}</p>
                    <p className="font-mono text-sm mt-1 break-words">{others.length ? <Diff a={mine} b={others.map(([, v]) => v).join(' ')} /> : mine}</p>
                  </div>
                  <div className="p-4">
                    <p className="text-[10px] uppercase tracking-widest text-[#0E1B2C]/50">Compared with</p>
                    {others.length === 0 && <p className="text-xs text-[#0E1B2C]/50 mt-1">Checked on its own.</p>}
                    {others.map(([k, v]) => <p key={k} className="text-sm mt-1"><span className="text-[11px] text-[#0E1B2C]/50">{colLabel(k)}: </span><span className="font-mono break-words"><Diff a={v} b={mine} /></span></p>)}
                  </div>
                </div>
                <p className="px-4 py-2 text-xs text-[#0E1B2C]/70 border-t border-gray-100">
                  {c.why}{c.similarity !== undefined && ` Similarity ${c.similarity.toFixed(2)}.`}{c.retries ? ` Retried ${c.retries} time${c.retries === 1 ? '' : 's'}.` : ''}
                  {c.modelFlag ? ` Model flag: ${c.modelFlag}` : ''}{c.rule && ` Rule ${c.rule.id}: ${c.rule.text}, approved by ${c.rule.approver}.`}
                  {c.partly && ` Partly confirmed: ${c.partly}`} <span className="text-[#0E1B2C]/40">{c.cite}</span>
                </p>
              </div>
            )
          })}
        </section>
      </div>}
      {alone.length > 0 && <div className="mt-6 border border-gray-200">
        <p className="px-4 py-2 bg-[#ECE8DD] text-[10px] uppercase tracking-widest text-[#0E1B2C]/50">Checks with nothing to compare</p>
        {alone.map((c) => (
          <div key={c.id} className="flex justify-between items-center gap-3 px-4 py-2 border-t border-gray-100 text-sm">
            <span>{c.label}<span className="block text-xs text-[#0E1B2C]/60">{c.why}</span></span>
            <Pill s={c.status} />
          </div>
        ))}
      </div>}
    </div>
  )
}
