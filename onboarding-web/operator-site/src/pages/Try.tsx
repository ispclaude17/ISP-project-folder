import { useEffect, useMemo, useState } from 'react'
import { Application, CheckResult, overall, runChecks } from '../lib/checks'
import { allCases, isSubmission } from '../lib/samples'
import { getSubmissions, saveSubmission, UploadedFile } from '../lib/store'
import { activeAliases, loadDecisions } from '../lib/rules'
import { AuthUser } from '../lib/auth'
import { btn, Card, Label, Page, PageHead, StatusPill } from '../ui'
import { VerificationEvidence } from '../components/VerificationEvidence'
import { RuleScreens } from '../components/RuleScreens'
import { DecisionPanel } from '../components/DecisionPanel'
import { LettersList } from '../components/LettersList'
import { Check, colLabel, DECISION_TEXT, DecisionRow, modelStepText, Tier, TIER_CLASS, TIER_TEXT, TIERS } from '../lib/verification'
import { currentDecisions, listRuns, loadChecks, loadDecisions as loadRunDecisions, RunRow } from '../lib/verificationApi'

type Decision = 'approve' | 'more' | 'reject'
interface Closed { decision: Decision; reason: string; by: string; at: string }
const KEY = 'oc_cases'
const load = (): Record<string, Closed> => JSON.parse(localStorage.getItem(KEY) || '{}')
const DEC_LABEL: Record<Decision, string> = { approve: 'Approved', more: 'More documents requested', reject: 'Rejected' }
const fmt = () => new Date().toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' })

function Fields({ a }: { a: Application }) {
  const rows: [string, string, string][] = [
    ['Business name', a.businessName, 'Application form'],
    ['Business name', a.gstName, 'GST certificate'],
    ['PAN', a.pan, 'PAN card'],
    ['GSTIN', a.gstin, 'GST certificate'],
    ['State', a.state, 'Application form'],
    ['Address', a.addressForm, 'Application form'],
    ['Address', a.addressGst, 'GST certificate'],
    ['Licence valid until', a.licenceExpiry, 'Trade licence'],
  ]
  return (
    <dl className="text-sm divide-y divide-gray-200 border border-gray-200">
      {rows.map(([k, v, src], i) => (
        <div key={i} className="grid grid-cols-6 gap-3 px-4 py-2.5">
          <dt className="col-span-2 text-[#191919]/50">{k}</dt>
          <dd className="col-span-3 font-mono text-[13px] break-words">{v}</dd>
          <dd className="col-span-1 text-xs text-[#191919]/40 text-right">{src}</dd>
        </div>
      ))}
    </dl>
  )
}

const DOC_NAMES: Record<string, string> = { form: 'Application form', pan: 'PAN card', gst: 'GST certificate', licence: 'Trade licence' }

function Uploads({ id }: { id: string }) {
  const files = getSubmissions().find((s) => s.id === id)?.files ?? {}
  const [big, setBig] = useState<string | null>(null)
  return (
    <div>
      <Label>Documents submitted</Label>
      <div className="mt-3 grid sm:grid-cols-4 gap-3">
        {Object.entries(DOC_NAMES).map(([k, label]) => {
          const f = files[k] as UploadedFile | string | undefined
          const up = typeof f === 'string' ? { name: f, size: '', kind: 'pdf' as const } : f
          return (
            <div key={k} className="border border-gray-200 p-3 text-sm">
              <p className="font-medium">{label}</p>
              {!up ? <p className="mt-2 text-xs text-red-700">Missing</p> : up.preview ? (
                <button onClick={() => setBig(up.preview!)} className="mt-2 block w-full"><img src={up.preview} alt={label} className="w-full h-28 object-cover border border-gray-200" /></button>
              ) : (
                <div className="mt-2 h-28 bg-[#F4F3F3] flex items-center justify-center text-xs text-[#191919]/50">PDF</div>
              )}
              {up && <p className="mt-2 text-xs text-[#191919]/50 break-all">{up.name} {up.size && `· ${up.size}`}</p>}
            </div>
          )
        })}
      </div>
      {big && <div onClick={() => setBig(null)} className="fixed inset-0 z-[60] bg-black/70 flex items-center justify-center p-6 cursor-zoom-out"><img src={big} alt="" className="max-h-full max-w-full" /></div>}
    </div>
  )
}

function Results({ results }: { results: CheckResult[] }) {
  return (
    <ul className="divide-y divide-gray-200 border border-gray-200">
      {results.map((r) => (
        <li key={r.id} className="px-4 py-3 flex flex-col sm:flex-row sm:items-start gap-2 sm:gap-4">
          <div className="sm:w-44 shrink-0">
            <p className="text-sm font-medium">{r.title}</p>
            <p className="text-xs text-[#191919]/40">{r.source}</p>
          </div>
          <p className="flex-1 text-sm text-[#191919]/70">{r.detail}</p>
          <StatusPill s={r.status} />
        </li>
      ))}
    </ul>
  )
}

const tier = (s: string) => (s === 'failed' ? 'High' : s === 'review' ? 'Medium' : 'Low')

function CaseView({ app, user, saved, onSave, onBack }: { app: Application; user: AuthUser; saved?: Closed; onSave: (c: Closed) => void; onBack: () => void }) {
  const aliases = useMemo(() => activeAliases(loadDecisions()), [])
  const results = useMemo(() => runChecks(app, aliases), [app, aliases])
  const flags = results.filter((r) => r.status !== 'verified')
  const [acked, setAcked] = useState<Record<string, boolean>>({})
  const [decision, setDecision] = useState<Decision | ''>('')
  const [reason, setReason] = useState('')
  const closed = saved
  const can = flags.every((f) => acked[f.id]) && decision !== '' && reason.trim().length > 3
  const who = user.email.split('@')[0]

  return (
    <Page>
      <div className="pt-28 sm:pt-32">
        <button onClick={onBack} className="text-sm text-[#191919]/60 hover:text-[#191919] transition-colors duration-200">← Back to queue</button>
        <div className="mt-4 flex flex-wrap items-end justify-between gap-4">
          <div>
            <Label>{app.ref}</Label>
            <h1 className="mt-2 font-serif text-3xl sm:text-4xl tracking-tight leading-tight">{app.businessName}</h1>
            <p className="mt-2 text-sm text-[#191919]/60">Submitted {app.submitted} · Branch officer {app.officer} · Run 1</p>
          </div>
          <StatusPill s={overall(results)} />
        </div>
      </div>

      <div className="mt-10 grid gap-8">
        {isSubmission(app.id) && <Uploads id={app.id} />}
        <div><Label>Documents read</Label><div className="mt-3"><Fields a={app} /></div></div>
        <div>
          <Label>Verification · {results.length} checks · completed in 0.4 s</Label>
          <div className="mt-3"><Results results={results} /></div>
        </div>
        <div>
          <Label>Case summary</Label>
          <Card className="mt-3 text-sm text-[#191919]/80 flex flex-wrap gap-x-10 gap-y-2">
            <span>Risk tier <strong className="text-[#191919]">{tier(overall(results))}</strong></span>
            <span>{flags.length} item{flags.length === 1 ? '' : 's'} flagged</span>
            <span>Sources: application form, PAN card, GST certificate, trade licence, registry</span>
          </Card>
        </div>

        {closed ? (
          <div>
            <Label>Decision on record</Label>
            <Card className="mt-3 text-sm text-[#191919]/80 leading-relaxed">
              <p className="font-medium">{DEC_LABEL[closed.decision]}</p>
              <p className="mt-2">{closed.reason}</p>
              <p className="mt-3 text-xs text-[#191919]/40">Signed off by {closed.by} · {closed.at} · letter queued for the applicant</p>
            </Card>
          </div>
        ) : (
          <div>
            <Label>Your decision</Label>
            <Card className="mt-3 grid gap-4">
              {flags.length > 0 && (
                <div className="grid gap-2">
                  <p className="text-sm font-medium">Acknowledge every flag</p>
                  {flags.map((f) => (
                    <label key={f.id} className="flex items-center gap-3 text-sm cursor-pointer">
                      <input type="checkbox" checked={!!acked[f.id]} onChange={(e) => setAcked({ ...acked, [f.id]: e.target.checked })} />
                      <span>{f.title}: <span className="text-[#191919]/60">{f.status === 'failed' ? 'failed' : 'needs review'}</span></span>
                    </label>
                  ))}
                </div>
              )}
              <div className="flex flex-wrap gap-2">
                {(Object.keys(DEC_LABEL) as Decision[]).map((d) => (
                  <button key={d} onClick={() => setDecision(d)} className={`px-4 py-2 text-sm transition-all duration-200 ${decision === d ? 'bg-[#191919] text-white' : 'bg-[#F4F3F3] hover:bg-[#eaeaea]'}`}>{DEC_LABEL[d]}</button>
                ))}
              </div>
              <textarea className="border border-gray-200 p-3 text-sm min-h-[72px] focus:outline-none focus:border-[#191919]" placeholder="Reason for the decision" value={reason} onChange={(e) => setReason(e.target.value)} />
              <div className="flex items-center gap-4">
                <button className={`px-6 py-3 ${btn}`} disabled={!can} onClick={() => onSave({ decision: decision as Decision, reason, by: who, at: fmt() })}>Sign off</button>
                {!can && <span className="text-xs text-[#191919]/50">Sign-off unlocks after every flag is acknowledged, a decision is chosen and a reason is written.</span>}
              </div>
            </Card>
          </div>
        )}
      </div>
    </Page>
  )
}

const RUN_PREFIX = 'verification:'

function TierPill({ t }: { t: Tier }) {
  return <span className={`inline-block whitespace-nowrap text-[11px] uppercase tracking-wider font-medium border px-2 py-0.5 ${TIER_CLASS[t]}`}>{TIER_TEXT[t]}</span>
}

function VerificationRun({ run, decisions, onChanged, onBack }: { run: RunRow; decisions: DecisionRow[]; onChanged: () => void; onBack: () => void }) {
  const [checks, setChecks] = useState<Check[] | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { loadChecks(run.id).then(setChecks).catch((e) => setErr(e.message)) }, [run.id])
  return (
    <Page>
      <div className="pt-28 sm:pt-32">
        <button onClick={onBack} className="text-sm text-[#191919]/60 hover:text-[#191919] transition-colors duration-200">← Back to queue</button>
        <Label>Verification result · Run {run.run} · attempt {run.attempt} · as of {run.as_of}</Label>
        <h1 className="mt-2 font-serif text-3xl sm:text-4xl tracking-tight leading-tight">{run.business_name}</h1>
        <p className="mt-2 text-sm text-[#191919]/60">{run.business_type.replace('_', ' ')} · {run.contact_email ? <>contact <a className="underline" href={`mailto:${run.contact_email}`}>{run.contact_email}</a> · </> : null} checked {new Date(run.created_at).toLocaleString('en-GB')}</p>
      </div>
      <DecisionPanel caseId={run.case_id} run={run.run} tier={run.tier ?? 'medium'} reasons={run.tier_reasons ?? []}
        decision={decisions[decisions.length - 1]} history={decisions} onDone={onChanged} />
      <LettersList caseId={run.case_id} refresh={decisions.length} />
      <div className="mt-6 text-sm">
        <p className="text-[#191919]/70">{modelStepText(run.model_step)} Rule set version {run.rule_set_version ?? 0}.</p>
        {(run.flags ?? []).length > 0 && <div className="mt-3 border border-amber-200 bg-amber-50 px-4 py-3">
          <p className="text-[10px] uppercase tracking-widest text-amber-800">Flags from Intake, unchanged</p>
          {run.flags.map((f, i) => <p key={i} className="mt-1"><span className="font-mono text-[13px]">{f.code}</span> · {f.subject}{f.documents?.length ? ` (${f.documents.map(colLabel).join(', ')})` : ''}</p>)}
        </div>}
      </div>
      <div className="mt-6">
        {err && <p className="text-sm text-red-700">{err}</p>}
        {!checks && !err && <p className="text-sm text-[#191919]/60">Loading…</p>}
        {checks && <VerificationEvidence checks={checks} />}
      </div>
    </Page>
  )
}

/** Handed-over applications from the Verification agent, separated by tier. Verified and low risk are decided by the agent. */
function VerificationQueue({ runs, decisionOf, closed, filter, setFilter, onOpen }: {
  runs: RunRow[]; decisionOf: (r: RunRow) => DecisionRow | undefined; closed: boolean; filter: Tier | 'all'; setFilter: (t: Tier | 'all') => void; onOpen: (id: string) => void
}) {
  const seen = new Set<string>()
  const latest = runs.filter((r) => { const k = `${r.case_id}:${r.run}`; if (seen.has(k)) return false; seen.add(k); return true })
  const inTab = latest.filter((r) => closed === !!decisionOf(r))
  const count = (t: Tier) => inTab.filter((r) => (r.tier ?? 'medium') === t).length
  const rows = inTab.filter((r) => filter === 'all' || (r.tier ?? 'medium') === filter).sort((a, b) => TIERS.indexOf(a.tier ?? 'medium') - TIERS.indexOf(b.tier ?? 'medium'))
  if (latest.length === 0) return null
  return (
    <div className="mb-8">
      <h2 className="font-serif text-2xl tracking-tight mb-1">{closed ? 'Decided applications' : 'Applications waiting'}</h2>
      <p className="text-sm text-[#191919]/60 mb-3">{closed ? 'Decisions made by the agent and by operators. An automatic decision can be reopened.' : 'Verified applications are approved by the agent and low risk ones decided by it; medium and high risk wait here for an operator.'}</p>
      <div className="flex flex-wrap gap-2 mb-3">
        <button onClick={() => setFilter('all')} className={`px-3 py-1.5 text-sm border ${filter === 'all' ? 'bg-[#191919] text-white border-[#191919]' : 'border-gray-300'}`}>All ({inTab.length})</button>
        {TIERS.map((t) => <button key={t} onClick={() => setFilter(t)} className={`px-3 py-1.5 text-sm border ${filter === t ? 'bg-[#191919] text-white border-[#191919]' : 'border-gray-300'}`}>{TIER_TEXT[t]} ({count(t)})</button>)}
      </div>
      <div className="border border-gray-200 overflow-x-auto">
        <table className="w-full text-sm min-w-[640px]">
          <thead className="bg-[#F4F3F3] text-left text-[11px] uppercase tracking-wider text-[#191919]/50">
            <tr><th className="px-4 py-3 font-medium">Run</th><th className="px-4 py-3 font-medium">Applicant</th><th className="px-4 py-3 font-medium">Checked</th><th className="px-4 py-3 font-medium">Tier</th><th className="px-4 py-3 font-medium">{closed ? 'Decision' : 'Who decides'}</th></tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {rows.length === 0 && <tr><td colSpan={5} className="px-4 py-4 text-[#191919]/50">Nothing here.</td></tr>}
            {rows.map((r) => {
              const d = decisionOf(r)
              const t = r.tier ?? 'medium'
              return (
                <tr key={r.id} onClick={() => onOpen(r.id)} className="hover:bg-[#F4F3F3]/60 cursor-pointer transition-colors duration-200">
                  <td className="px-4 py-3 font-mono text-[13px]">RUN-{r.run}</td>
                  <td className="px-4 py-3 font-medium">{r.business_name}</td>
                  <td className="px-4 py-3 text-[#191919]/60">{r.as_of}</td>
                  <td className="px-4 py-3"><TierPill t={t} /></td>
                  <td className="px-4 py-3">{d ? `${DECISION_TEXT[d.decision]} · ${d.decided_by}${d.auto ? ' (automatic)' : ''}` : (t === 'verified' || t === 'low') ? 'Agent (pending)' : 'Operator'}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export default function Workspace({ user, startOn = 'open' }: { user: AuthUser | null; startOn?: 'open' | 'rules' }) {
  const [open, setOpen] = useState<string | null>(null)
  const [tab, setTab] = useState<'open' | 'closed' | 'rules'>(startOn)
  const [saved, setSaved] = useState<Record<string, Closed>>(load)
  const [, tick] = useState(0)
  useEffect(() => { const t = setInterval(() => tick((n) => n + 1), 1500); return () => clearInterval(t) }, [])
  const SAMPLES = allCases()
  const aliases = useMemo(() => activeAliases(loadDecisions()), [open])
  const [runs, setRuns] = useState<RunRow[]>([])
  const [decisions, setDecisions] = useState<DecisionRow[]>([])
  const [tierFilter, setTierFilter] = useState<Tier | 'all'>('all')
  const [version, setVersion] = useState(0)
  useEffect(() => { if (user) { listRuns().then(setRuns); loadRunDecisions().then(setDecisions) } }, [user, open, version])
  const now = currentDecisions(decisions)
  const decisionOf = (r: RunRow) => now[`${r.case_id}:${r.run}`]

  if (!user)
    return (
      <Page>
        <PageHead label="Workspace" title="Operators only" intro="Log in with your staff account to open the case queue." />
        <a href="#/login" className={`inline-block px-6 py-3 ${btn}`}>Log in</a>
      </Page>
    )

  const closedOf = (a: Application): Closed | undefined => saved[a.id] ?? a.closed
  const list = SAMPLES.filter((a) => (tab === 'open' ? !closedOf(a) : !!closedOf(a)))
  const openRun = open?.startsWith(RUN_PREFIX) ? runs.find((r) => r.id === open.slice(RUN_PREFIX.length)) : undefined
  if (openRun) return <VerificationRun run={openRun} decisions={decisions.filter((d) => d.case_id === openRun.case_id && d.run === openRun.run)} onChanged={() => setVersion((v) => v + 1)} onBack={() => setOpen(null)} />
  const sel = SAMPLES.find((a) => a.id === open)
  if (sel)
    return <CaseView key={sel.id} app={sel} user={user} saved={closedOf(sel)} onBack={() => setOpen(null)} onSave={(c) => {
      if (isSubmission(sel.id)) { const s = getSubmissions().find((x) => x.id === sel.id); if (s) saveSubmission({ ...s, decision: c }); tick((n) => n + 1); return }
      const n = { ...saved, [sel.id]: c }; setSaved(n); localStorage.setItem(KEY, JSON.stringify(n))
    }} />

  return (
    <Page>
      <PageHead label="Workspace" title="Case queue" intro="Open a case to see the evidence, acknowledge each flag, and decide. The checks are already done when you open it." />
      <div className="flex gap-2 mb-4">
        {(['open', 'closed', 'rules'] as const).map((t) => (
          <button key={t} onClick={() => setTab(t)} className={`px-4 py-2 text-sm capitalize transition-all duration-200 ${tab === t ? 'bg-[#191919] text-white' : 'bg-[#F4F3F3] hover:bg-[#eaeaea]'}`}>
            {t === 'rules' ? 'Rules' : `${t} (${SAMPLES.filter((a) => (t === 'open' ? !closedOf(a) : !!closedOf(a))).length})`}
          </button>
        ))}
      </div>
      {tab === 'rules' && <RuleScreens />}
      {tab !== 'rules' && <VerificationQueue runs={runs} decisionOf={decisionOf} closed={tab === 'closed'} filter={tierFilter} setFilter={setTierFilter} onOpen={(id) => setOpen(RUN_PREFIX + id)} />}
      {tab !== 'rules' && <div className="border border-gray-200 overflow-x-auto">
        <table className="w-full text-sm min-w-[640px]">
          <thead className="bg-[#F4F3F3] text-left text-[11px] uppercase tracking-wider text-[#191919]/50">
            <tr><th className="px-4 py-3 font-medium">Case</th><th className="px-4 py-3 font-medium">Applicant</th><th className="px-4 py-3 font-medium">Submitted</th><th className="px-4 py-3 font-medium">Officer</th><th className="px-4 py-3 font-medium">{tab === 'open' ? 'Check result' : 'Decision'}</th></tr>
          </thead>
          <tbody className="divide-y divide-gray-200">
            {list.map((a) => {
              const c = closedOf(a)
              return (
                <tr key={a.id} onClick={() => setOpen(a.id)} className="hover:bg-[#F4F3F3]/60 cursor-pointer transition-colors duration-200">
                  <td className="px-4 py-3 font-mono text-[13px]">{a.ref}</td>
                  <td className="px-4 py-3 font-medium">{a.businessName}</td>
                  <td className="px-4 py-3 text-[#191919]/60">{a.submitted}</td>
                  <td className="px-4 py-3 text-[#191919]/60">{a.officer}</td>
                  <td className="px-4 py-3">{c ? DEC_LABEL[c.decision] : <StatusPill s={overall(runChecks(a, aliases))} />}</td>
                </tr>
              )
            })}
            {list.length === 0 && <tr><td colSpan={5} className="px-4 py-8 text-center text-[#191919]/50">Nothing here.</td></tr>}
          </tbody>
        </table>
      </div>}
    </Page>
  )
}
