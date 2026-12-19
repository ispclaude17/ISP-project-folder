import type { Fields } from './store'
import { gstinCheckChar } from './checks'

export type DocKey = 'form' | 'pan' | 'gst' | 'licence'
export interface Parsed { values: Partial<Fields>; shown: [string, string][]; missing: string[] }

const STATE_CODES: Record<string, string> = { '07': 'Delhi', '08': 'Rajasthan', '24': 'Gujarat', '27': 'Maharashtra', '29': 'Karnataka', '33': 'Tamil Nadu' }
export const STATES = Object.values(STATE_CODES)
const MONTHS = ['jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec']

const clean = (s: string) => s.replace(/[|_]+/g, ' ').replace(/\s+/g, ' ').trim()

// Find "Label: value" on one line. Tolerates OCR slips such as ";" or "." for ":".
function grab(text: string, labels: string[]): string | undefined {
  for (const line of text.split('\n')) {
    for (const l of labels) {
      const m = clean(line).match(new RegExp('^' + l + '\\s*[:;.\\-–]\\s*(.+)$', 'i'))
      if (m && m[1].trim().length > 1) return m[1].trim()
    }
  }
}

export function findPan(text: string): string | undefined {
  const m = text.toUpperCase().match(/\b[A-Z]{5}\s?[0-9]{4}\s?[A-Z]\b/)
  return m?.[0].replace(/\s/g, '')
}
const GSTIN_SHAPE = /^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/
const checkOk = (g: string) => g.length === 15 && gstinCheckChar(g.slice(0, 14)) === g[14]

// OCR sometimes adds or drops one character. The GSTIN's own check digit lets us repair that
// safely: a repair is only accepted if exactly one candidate has the right shape and check digit.
export function findGstin(text: string): string | undefined {
  const up = text.toUpperCase()
  const strict = up.match(/\b\d{2}\s?[A-Z]{5}\s?\d{4}\s?[A-Z]\s?[1-9A-Z]\s?Z\s?[0-9A-Z]\b/)
  if (strict) return strict[0].replace(/\s/g, '')
  const line = up.split('\n').map((l) => l.match(/GSTIN\s*[:;.\-–]?\s*([A-Z0-9 ]{14,18})/)?.[1]).find(Boolean)
  if (!line) return undefined
  const tok = line.replace(/\s/g, '')
  if (tok.length === 15) return tok
  if (tok.length === 16) {
    const fixes = new Set<string>()
    for (let i = 0; i < 16; i++) { const c = tok.slice(0, i) + tok.slice(i + 1); if (GSTIN_SHAPE.test(c) && checkOk(c)) fixes.add(c) }
    if (fixes.size === 1) return [...fixes][0]
  }
  return undefined
}

export function findDate(s: string): string | undefined {
  let m = s.match(/(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})/)
  if (m) return `${m[1]}-${m[2].padStart(2, '0')}-${m[3].padStart(2, '0')}`
  m = s.match(/(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})/)
  if (m) return `${m[3]}-${m[2].padStart(2, '0')}-${m[1].padStart(2, '0')}`
  m = s.match(/(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?,?\s+(\d{4})/)
  if (m) { const i = MONTHS.indexOf(m[2].toLowerCase()); if (i >= 0) return `${m[3]}-${String(i + 1).padStart(2, '0')}-${m[1].padStart(2, '0')}` }
}

const stateIn = (s: string) => STATES.find((st) => s.toLowerCase().includes(st.toLowerCase()))

export function parseDocument(key: DocKey, raw: string): Parsed {
  const text = raw.replace(/\r/g, '')
  const values: Partial<Fields> = {}
  const shown: [string, string][] = []
  const missing: string[] = []
  const take = (label: string, field: keyof Fields, v: string | undefined) => {
    if (v) { (values as Record<string, string>)[field] = v; shown.push([label, v]) } else missing.push(label)
  }

  if (key === 'form') {
    take('Business name', 'businessName', grab(text, ['business name', 'name of (?:the )?(?:business|firm|company)', 'name of applicant']))
    const addr = grab(text, ['registered address', 'address of (?:the )?business', 'business address', 'address'])
    take('Registered address', 'addressForm', addr)
    const st = (grab(text, ['state']) && stateIn(grab(text, ['state'])!)) || (addr && stateIn(addr))
    take('State', 'state', st || undefined)
  } else if (key === 'pan') {
    take('PAN', 'pan', findPan(text))
  } else if (key === 'gst') {
    take('GSTIN', 'gstin', findGstin(text))
    take('Legal name', 'gstName', grab(text, ['legal name(?: of (?:the )?business)?', 'name of (?:the )?registered (?:business|person)']))
    take('Address', 'addressGst', grab(text, ['principal place of business', 'address of principal place of business', 'address']))
  } else if (key === 'licence') {
    const line = grab(text, ['valid (?:until|upto|up to|till)', 'valid through', 'expiry(?: date)?', 'expires(?: on)?', 'date of expiry'])
    take('Valid until', 'licenceExpiry', line ? findDate(line) : undefined)
  }
  return { values, shown, missing }
}
