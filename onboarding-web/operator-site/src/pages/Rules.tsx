import { useEffect, useMemo, useState } from 'react'
import { overall, runChecks } from '../lib/checks'
import { allCases } from '../lib/samples'
import { activeAliases, Decision, deriveProposals, loadDecisions, preview, PROPOSALS, ruleOf, saveDecisions } from '../lib/rules'
import { AuthUser } from '../lib/auth'
import { btn, Card, H2, Label, Page, PageHead, Section, StatusPill } from '../ui'

const CORE: [string, string][] = [
  ['PAN shape', 'Five letters, four digits, one letter.'],
  ['GSTIN check digit', 'The last character must match the calculated digit.'],
  ['GSTIN contains the PAN', 'Characters 3 to 12 of the GSTIN equal the PAN.'],
  ['State code', 'The first two GSTIN digits match the state on the form.'],
  ['Name match', 'Verified at 0.95 similarity or more, needs review from 0.70, failed below.'],
  ['Address match', 'Verified at 0.90 or more, needs review from 0.60, failed below.'],
  ['Licence validity', 'Valid only if it ends on or after the as-of date.'],
]

const fmt = () => new Date().toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })

export default function Rules({ user }: { user: AuthUser | null }) {
  const [, tick] = useState(0)
  useEffect(() => { const t = setInterval(() => tick((n) => n + 1), 2000); return () => clearInterval(t) }, [])
  const SAMPLES = allCases()
  const [dec, setDec] = useState<Record<string, Decision>>(loadDecisions)
  const [sel, setSel] = useState<string | null>(null)
  const [reason, setReason] = useState('')
  const [replay, setReplay] = useState(false)

  const approved = useMemo(() => activeAliases(dec), [dec])
  const derivedKey = SAMPLES.map((c) => c.id).join(',') + '|' + approved.map((a) => a.from + a.to).join(',')
  const derived = useMemo(() => deriveProposals(SAMPLES, approved), [derivedKey])
  const pairKey = (p: { from: string; to: string }) => [p.from, p.to].sort().join('|')
  const covered = new Set(PROPOSALS.map(pairKey))
  const all = [...PROPOSALS, ...derived.filter((d) => !covered.has(pairKey(d)))]
  const pending = all.filter((p) => !dec[p.id])
  const proposal = all.find((p) => p.id === sel)
  const moved = useMemo(() => (proposal ? preview(SAMPLES, approved, [{ from: proposal.from, to: proposal.to }]) : []), [proposal, approved])
  const wrong = moved.filter((m) => m.wrong)

  if (!user)
    return (
      <Page>
        <PageHead label="Rules" title="Operators only" intro="Log in with your staff account to manage rules." />
        <a href="#/login" className={`inline-block px-6 py-3 ${btn}`}>Log in</a>
      </Page>
    )

  const decide = (status: Decision['status']) => {
    if (!proposal) return
    const n = { ...dec, [proposal.id]: { status, reason, by: user.email.split('@')[0], at: fmt(), rule: proposal } }
    setDec(n); saveDecisions(n); setSel(null); setReason('')
  }
  const revoke = (id: string) => { const n = { ...dec }; delete n[id]; setDec(n); saveDecisions(n) }
  const baseline = useMemo(() => SAMPLES.map((c) => ({ c, b: overall(runChecks(c, [])), n: overall(runChecks(c, approved)) })), [approved])
  const changed = baseline.filter((x) => x.b !== x.n)

  return (
    <Page>
      <PageHead label="Rules" title="How the checker learns, under your control" intro="The checker suggests a rule from the exact words that differ in items stuck in review. You see what it would change on past cases, then approve or reject. Only approved rules are applied, and only by code." />

      <div className="grid sm:grid-cols-4 gap-2 text-sm">
        {['Checker suggests', 'You preview on past cases', 'You approve or reject', 'Code applies it'].map((s, i) => (
          <div key={s} className={`px-4 py-3 ${i === 2 ? 'bg-[#191919] text-white' : 'bg-[#F4F3F3]'}`}><span className={i === 2 ? 'text-white/60' : 'text-[#191919]/40'}>{i + 1}</span> <span className="ml-2">{s}</span></div>
        ))}
      </div>

      <Section>
        <H2>Suggested rules ({pending.length})</H2>
        <div className="mt-6 grid gap-3">
          {pending.length === 0 && <p className="text-sm text-[#191919]/60">No suggestions waiting. New ones appear when items pile up in review.</p>}
          {pending.map((p) => (
            <Card key={p.id} className={sel === p.id ? 'border-[#191919]' : ''}>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <p className="text-xs text-[#191919]/40 font-mono">{p.id} · {p.type}</p>
                  <p className="mt-1 font-medium">Treat <span className="font-mono bg-[#F4F3F3] px-1.5 py-0.5">{p.from}</span> as <span className="font-mono bg-[#F4F3F3] px-1.5 py-0.5">{p.to}</span> when comparing names</p>
                </div>
                <button className={`px-4 py-2 ${btn}`} onClick={() => { setSel(sel === p.id ? null : p.id); setReason('') }}>{sel === p.id ? 'Close' : 'Review'}</button>
              </div>
              <p className="mt-3 text-sm text-[#191919]/70"><strong className="text-[#191919] font-medium">Seen:</strong> {p.evidence}</p>
              <p className="mt-1 text-sm text-[#191919]/70"><strong className="text-[#191919] font-medium">Why:</strong> {p.reason}</p>
              <p className="mt-1 text-sm text-[#191919]/70"><strong className="text-[#191919] font-medium">Risk:</strong> {p.risk}</p>

              {sel === p.id && (
                <div className="mt-5 pt-5 border-t border-gray-200 grid gap-4">
                  <Label>Preview on {SAMPLES.length} past and queued cases</Label>
                  {moved.length === 0 ? <p className="text-sm text-[#191919]/60">This rule would not change any case.</p> : (
                    <ul className="border border-gray-200 divide-y divide-gray-200 text-sm">
                      {moved.map((m) => (
                        <li key={m.app.id} className="px-4 py-2.5 flex flex-wrap items-center gap-x-4 gap-y-1">
                          <span className="font-mono text-[13px] text-[#191919]/50">{m.app.ref}</span>
                          <span className="font-medium flex-1">{m.app.businessName}</span>
                          <span className="flex items-center gap-2 text-[#191919]/50">name check <StatusPill s={m.before} /> → <StatusPill s={m.after} /></span>
                          {m.wrong && <span className="w-full text-xs text-red-700">An analyst rejected this case earlier ("{m.app.closed?.reason}"). With this rule its name would pass.</span>}
                        </li>
                      ))}
                    </ul>
                  )}
                  {wrong.length > 0 && <p className="text-sm text-red-700">Warning: {wrong.length} previously rejected case{wrong.length > 1 ? 's' : ''} would look clean on names. Reject this rule or accept the risk in your reason.</p>}
                  <textarea className="border border-gray-200 p-3 text-sm min-h-[64px] focus:outline-none focus:border-[#191919]" placeholder="Reason for your decision (kept in the log)" value={reason} onChange={(e) => setReason(e.target.value)} />
                  <div className="flex gap-3">
                    <button className={`px-5 py-2.5 ${btn}`} disabled={reason.trim().length < 4} onClick={() => decide('approved')}>Approve rule</button>
                    <button className="px-5 py-2.5 text-sm bg-[#F4F3F3] hover:bg-[#eaeaea] transition-all duration-200 disabled:opacity-40" disabled={reason.trim().length < 4} onClick={() => decide('rejected')}>Reject</button>
                  </div>
                </div>
              )}
            </Card>
          ))}
        </div>
      </Section>

      <Section>
        <H2>Active rules</H2>
        <p className="mt-3 text-sm text-[#191919]/70 max-w-xl">Core rules are fixed in code. Learned rules are the ones you approved. Revoking one takes effect immediately.</p>
        <div className="mt-6 grid md:grid-cols-2 gap-3">
          <Card>
            <p className="font-medium">Core rules</p>
            <ul className="mt-3 divide-y divide-gray-200 text-sm">{CORE.map(([t, d]) => <li key={t} className="py-2"><span className="font-medium">{t}.</span> <span className="text-[#191919]/70">{d}</span></li>)}</ul>
          </Card>
          <Card>
            <p className="font-medium">Learned rules</p>
            {Object.keys(dec).length === 0 ? <p className="mt-3 text-sm text-[#191919]/60">None yet.</p> : (
              <ul className="mt-3 divide-y divide-gray-200 text-sm">
                {Object.entries(dec).map(([id, d0]) => ({ p: ruleOf(id, d0), id })).filter((x): x is { p: NonNullable<ReturnType<typeof ruleOf>>; id: string } => !!x.p).map(({ p }) => (
                  <li key={p.id} className="py-2.5">
                    <div className="flex items-center justify-between gap-3">
                      <span><span className="font-mono">{p.from}</span> → <span className="font-mono">{p.to}</span> <span className="text-[#191919]/40">({p.id})</span></span>
                      <span className="flex items-center gap-3"><span className={dec[p.id].status === 'approved' ? 'text-emerald-800' : 'text-[#191919]/50'}>{dec[p.id].status}</span>
                        <button className="text-xs underline text-[#191919]/60" onClick={() => revoke(p.id)}>{dec[p.id].status === 'approved' ? 'Revoke' : 'Reopen'}</button></span>
                    </div>
                    <p className="text-xs text-[#191919]/40 mt-1">{dec[p.id].by} · {dec[p.id].at} · {dec[p.id].reason}</p>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </Section>

      <Section>
        <H2>Replay</H2>
        <p className="mt-3 text-sm text-[#191919]/70 max-w-xl">Re-run every case with your approved rules and compare with the core rules alone, so you can see exactly what changed.</p>
        <button className={`mt-5 px-5 py-2.5 ${btn}`} onClick={() => setReplay(true)}>Replay all {SAMPLES.length} cases</button>
        {replay && (
          <div className="mt-5">
            <p className="text-sm mb-3">{changed.length === 0 ? 'No case changes with the current rules.' : `${changed.length} case${changed.length > 1 ? 's' : ''} moved.`}</p>
            <div className="border border-gray-200 overflow-x-auto">
              <table className="w-full text-sm min-w-[560px]">
                <thead className="bg-[#F4F3F3] text-left text-[11px] uppercase tracking-wider text-[#191919]/50"><tr><th className="px-4 py-3 font-medium">Case</th><th className="px-4 py-3 font-medium">Applicant</th><th className="px-4 py-3 font-medium">Core only</th><th className="px-4 py-3 font-medium">With your rules</th></tr></thead>
                <tbody className="divide-y divide-gray-200">
                  {baseline.map(({ c, b, n }) => (
                    <tr key={c.id} className={b !== n ? 'bg-amber-50/50' : ''}>
                      <td className="px-4 py-2.5 font-mono text-[13px]">{c.ref}</td><td className="px-4 py-2.5">{c.businessName}</td>
                      <td className="px-4 py-2.5"><StatusPill s={b} /></td><td className="px-4 py-2.5"><StatusPill s={n} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Section>
    </Page>
  )
}
