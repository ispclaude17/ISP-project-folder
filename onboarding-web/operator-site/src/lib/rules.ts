import { Alias, Application, normalise, overall, runChecks, Status } from './checks'

export type RuleType = 'abbreviation' | 'spacing' | 'word order' | 'spelling variant'

export interface Proposal {
  id: string
  from: string
  to: string
  type: RuleType
  reason: string
  risk: string
  evidence: string
}

// Suggested by the rule assistant (AI) from fragments of items stuck in "needs review".
// The assistant only proposes. A person approves. Code applies.
export const PROPOSALS: Proposal[] = [
  { id: 'R-101', from: 'shri', to: 'shree', type: 'spelling variant', evidence: '"Shri" against "Shree" in 3 queued cases', reason: 'Both are common romanisations of the same word in Indian business names.', risk: 'Can merge two genuinely different firms whose names differ only by this spelling. Check the preview for past cases where that happened.' },
  { id: 'R-102', from: 'sri', to: 'shree', type: 'spelling variant', evidence: '"Sri" against "Shree" in 1 queued case', reason: 'Another common romanisation of the same word.', risk: 'Low. Only applies to the whole word "sri".' },
  { id: 'R-103', from: '&', to: 'and', type: 'abbreviation', evidence: '"&" against "and" in 1 queued case', reason: 'The symbol and the word mean the same thing in a business name.', risk: 'Low. It does not change which letters or words identify the firm.' },
  { id: 'R-104', from: 'co', to: 'company', type: 'abbreviation', evidence: '"Co" against "Company" in 1 queued case', reason: 'Standard abbreviation of the word company.', risk: 'Low. Only applies to the whole word "co".' },
]

export interface Decision { status: 'approved' | 'rejected'; reason: string; by: string; at: string; rule?: Proposal }
const KEY = 'oc_rules'

export const loadDecisions = (): Record<string, Decision> => JSON.parse(localStorage.getItem(KEY) || '{}')
export const saveDecisions = (d: Record<string, Decision>) => localStorage.setItem(KEY, JSON.stringify(d))

// The rule a decision refers to: stored with the decision (for derived rules) or from the fixed list.
export const ruleOf = (id: string, d: Decision): Proposal | undefined => d.rule ?? PROPOSALS.find((p) => p.id === id)

export function activeAliases(d: Record<string, Decision>): Alias[] {
  return Object.entries(d)
    .filter(([, v]) => v.status === 'approved')
    .map(([id, v]) => ruleOf(id, v))
    .filter((p): p is Proposal => !!p)
    .map((p) => ({ from: p.from, to: p.to }))
}

// ---- suggestions worked out from the exact words that differ ----
const lev = (a: string, b: string): number => {
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)])
  for (let j = 1; j <= b.length; j++) d[0][j] = j
  for (let i = 1; i <= a.length; i++) for (let j = 1; j <= b.length; j++) d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1))
  return d[a.length][b.length]
}
const isSubseq = (s: string, l: string) => { let i = 0; for (const c of l) if (c === s[i]) i++; return i === s.length }

function classify(p: string, q: string): { from: string; to: string; type: RuleType } | null {
  if ((p === '&' && q === 'and') || (q === '&' && p === 'and')) return { from: '&', to: 'and', type: 'abbreviation' }
  const [sh, lo] = p.length <= q.length ? [p, q] : [q, p]
  if (sh.length >= 3 && (lo === sh + 's' || lo === sh + 'es')) return { from: lo, to: sh, type: 'spelling variant' } // plural against singular
  if (sh.length >= 2 && sh.length < lo.length && sh[0] === lo[0] && isSubseq(sh, lo)) return { from: sh, to: lo, type: 'abbreviation' }
  if (p.length >= 4 && q.length >= 4 && lev(p, q) <= 2) return { from: p, to: q, type: 'spelling variant' }
  return null
}

const REASON: Record<RuleType, (f: string, t: string) => string> = {
  'abbreviation': (f, t) => `"${f}" looks like a shortened form of "${t}".`,
  'spelling variant': (f, t) => `"${f}" and "${t}" differ by only ${lev(f, t)} letter${lev(f, t) > 1 ? 's' : ''}, which is typical of two spellings of the same word.`,
  'spacing': (f, t) => `"${f}" and "${t}" are the same letters written with and without a space.`,
  'word order': () => '',
}
const RISK: Record<RuleType, string> = {
  'abbreviation': 'Low to medium. Check the preview that no previously rejected case starts to pass.',
  'spelling variant': 'Can merge two genuinely different firms whose names differ only by this spelling. Check the preview for past cases where that happened.',
  'spacing': 'Low. Only the spacing changes, not the letters.',
  'word order': '',
}

export function deriveProposals(cases: Application[], approved: Alias[]): Proposal[] {
  const found = new Map<string, { f: string; t: string; type: RuleType; refs: string[] }>()
  for (const c of cases) {
    if (runChecks(c, approved).find((r) => r.id === 'name_match')?.status !== 'review') continue
    const a = normalise(c.businessName, approved).split(' '), b = normalise(c.gstName, approved).split(' ')
    const add = (x: { from: string; to: string; type: RuleType } | null) => {
      if (!x) return
      const k = [x.from, x.to].sort().join('|') // one rule per pair, whichever way round it was seen
      const e = found.get(k) ?? { f: x.from, t: x.to, type: x.type, refs: [] }
      if (!e.refs.includes(c.ref ?? c.id)) e.refs.push(c.ref ?? c.id)
      found.set(k, e)
    }
    if (a.length === b.length) {
      const diffs = a.map((w, i) => i).filter((i) => a[i] !== b[i])
      if (diffs.length > 0 && diffs.length <= 2) diffs.forEach((i) => add(classify(a[i], b[i])))
    } else if (a.join('') === b.join('')) {
      const [S, L] = a.length < b.length ? [a, b] : [b, a]
      const i = S.findIndex((w, k) => w !== L[k])
      for (const n of [2, 3]) if (i >= 0 && L.slice(i, i + n).join('') === S[i]) add({ from: L.slice(i, i + n).join(' '), to: S[i], type: 'spacing' })
    }
  }
  return [...found.values()].map(({ f, t, type, refs }) => ({
    id: 'D-' + f.replace(/\W+/g, '-') + '-' + t.replace(/\W+/g, '-'),
    from: f, to: t, type,
    evidence: `"${f}" against "${t}" in ${refs.length} case${refs.length > 1 ? 's' : ''} (${refs.slice(0, 2).join(', ')}${refs.length > 2 ? ', ...' : ''})`,
    reason: REASON[type](f, t), risk: RISK[type],
  }))
}

export interface Moved { app: Application; before: Status; after: Status; wrong: boolean }

export function preview(cases: Application[], base: Alias[], extra: Alias[]): Moved[] {
  const out: Moved[] = []
  for (const c of cases) {
    const before = overall(runChecks(c, base))
    const after = overall(runChecks(c, [...base, ...extra]))
    const nb = runChecks(c, base).find((r) => r.id === 'name_match')!.status
    const na = runChecks(c, [...base, ...extra]).find((r) => r.id === 'name_match')!.status
    if (nb !== na || before !== after) {
      // a move is "wrong" if a person previously rejected this case but the name check would now pass
      const wrong = c.closed?.decision === 'reject' && na === 'verified'
      out.push({ app: c, before: nb, after: na, wrong })
    }
  }
  return out
}
