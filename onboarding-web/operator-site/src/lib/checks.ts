export type Status = 'verified' | 'review' | 'failed'

export interface Application {
  id: string
  label: string
  story: string
  expected: Status
  businessName: string
  gstName: string
  pan: string
  gstin: string
  state: string
  addressForm: string
  addressGst: string
  licenceExpiry: string
  ref?: string
  submitted?: string
  officer?: string
  closed?: { decision: 'approve' | 'more' | 'reject'; reason: string; by: string; at: string }
}

export interface CheckResult {
  id: string
  title: string
  status: Status
  detail: string
  source: string
}

export const AS_OF = '2026-12-01'
const STATE_CODES: Record<string, string> = { Gujarat: '24', Maharashtra: '27', Karnataka: '29', Delhi: '07', Rajasthan: '08', 'Tamil Nadu': '33' }

export interface Alias { from: string; to: string }
const CHARS = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'

export function gstinCheckChar(first14: string): string {
  let sum = 0
  for (let i = 0; i < 14; i++) {
    const v = CHARS.indexOf(first14[i]) * (i % 2 === 0 ? 1 : 2)
    sum += Math.floor(v / 36) + (v % 36)
  }
  return CHARS[(36 - (sum % 36)) % 36]
}

export function makeGstin(stateCode: string, pan: string, entity = '1', z = 'Z'): string {
  const base = stateCode + pan + entity + z
  return base + gstinCheckChar(base)
}

export function normalise(s: string, aliases: Alias[] = []): string {
  let t = s
    .toLowerCase()
    .replace(/[.,]/g, ' ')
    .replace(/\bpvt\b/g, 'private')
    .replace(/\bltd\b/g, 'limited')
    .replace(/\bst\b/g, 'street')
    .replace(/\brd\b/g, 'road')
    .replace(/\s+/g, ' ')
    .trim()
  for (const al of aliases) {
    const esc = al.from.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    t = t.replace(new RegExp('(^|\\s)' + esc + '(?=\\s|$)', 'g'), '$1' + al.to)
  }
  return t
}

function lev(a: string, b: string): number {
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)])
  for (let j = 1; j <= b.length; j++) d[0][j] = j
  for (let i = 1; i <= a.length; i++)
    for (let j = 1; j <= b.length; j++)
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1))
  return d[a.length][b.length]
}

export function similarity(a: string, b: string, aliases: Alias[] = []): number {
  const x = normalise(a, aliases), y = normalise(b, aliases)
  const m = Math.max(x.length, y.length)
  return m === 0 ? 1 : 1 - lev(x, y) / m
}

function band(score: number, hi: number, lo: number): Status {
  return score >= hi ? 'verified' : score >= lo ? 'review' : 'failed'
}

export function runChecks(a: Application, aliases: Alias[] = []): CheckResult[] {
  const out: CheckResult[] = []
  const panOk = /^[A-Z]{5}[0-9]{4}[A-Z]$/.test(a.pan)
  out.push({
    id: 'pan_format', title: 'PAN format', source: 'PAN card',
    status: panOk ? 'verified' : 'failed',
    detail: panOk ? `${a.pan} has the correct 5 letters, 4 digits, 1 letter shape.` : `${a.pan} does not match the PAN shape.`,
  })
  const checkOk = a.gstin.length === 15 && gstinCheckChar(a.gstin.slice(0, 14)) === a.gstin[14]
  out.push({
    id: 'gstin_checksum', title: 'GSTIN check digit', source: 'GST certificate',
    status: checkOk ? 'verified' : 'failed',
    detail: checkOk ? 'The last character of the GSTIN is the correct check digit.' : 'The GSTIN check digit does not add up, so it is mistyped or invented.',
  })
  const contains = a.gstin.slice(2, 12) === a.pan
  out.push({
    id: 'gstin_pan', title: 'GSTIN contains the PAN', source: 'PAN card, GST certificate',
    status: contains ? 'verified' : 'failed',
    detail: contains ? 'Characters 3 to 12 of the GSTIN equal the PAN.' : `The GSTIN embeds ${a.gstin.slice(2, 12)}, but the PAN is ${a.pan}.`,
  })
  const code = STATE_CODES[a.state]
  const stateOk = code === a.gstin.slice(0, 2)
  out.push({
    id: 'state_code', title: 'State code', source: 'GST certificate, application form',
    status: stateOk ? 'verified' : 'failed',
    detail: stateOk ? `GSTIN starts with ${code}, which is ${a.state}.` : `GSTIN starts with ${a.gstin.slice(0, 2)}, but the form says ${a.state}.`,
  })
  const ns = similarity(a.businessName, a.gstName, aliases)
  out.push({
    id: 'name_match', title: 'Business name', source: 'Application form vs GST certificate',
    status: band(ns, 0.95, 0.7),
    detail: `"${a.businessName}" against "${a.gstName}": ${ns.toFixed(2)} similar (verify at 0.95, review at 0.70).`,
  })
  const as = similarity(a.addressForm, a.addressGst, aliases)
  out.push({
    id: 'address_match', title: 'Address', source: 'Application form vs GST certificate',
    status: band(as, 0.9, 0.6),
    detail: `Addresses are ${as.toFixed(2)} similar (verify at 0.90, review at 0.60).`,
  })
  const live = a.licenceExpiry >= AS_OF
  out.push({
    id: 'licence_expiry', title: 'Trade licence still valid', source: 'Trade licence',
    status: live ? 'verified' : 'failed',
    detail: live ? `Valid until ${a.licenceExpiry}, after the as-of date ${AS_OF}.` : `Expired on ${a.licenceExpiry}, before the as-of date ${AS_OF}.`,
  })
  return out
}

export function overall(results: CheckResult[]): Status {
  if (results.some((r) => r.status === 'failed')) return 'failed'
  if (results.some((r) => r.status === 'review')) return 'review'
  return 'verified'
}
