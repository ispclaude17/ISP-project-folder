// Verification result shapes (see CONTEXT.md, Verification).
export type CheckStatus = 'verified' | 'mismatch' | 'invalid' | 'expired' | 'needs_review' | 'source_unavailable' | 'not_checked'
export type Col = string  // document type (with "|person" for person documents), "registry_pan", "registry_gstin" or "declared"

const DOC_LABELS: Record<string, string> = {
  application_form: 'Application form', entity_pan: 'PAN card (business)', person_pan: 'PAN card (person)', identity_doc: 'Identity document',
  gst: 'GST certificate', udyam: 'Udyam certificate', shop_est: 'Shop establishment licence', trade_licence: 'Trade licence', iec: 'Import-export code',
  itr: 'Income tax return', utility_bill: 'Utility bill', premises_proof: 'Premises proof', partnership_deed: 'Partnership deed',
  firm_reg: 'Firm registration', cert_inc: 'Certificate of incorporation', moa: 'Memorandum of association', aoa: 'Articles of association',
  llp_agreement: 'LLP agreement', resolution: 'Board resolution', authority_letter: 'Authority letter', nominee_consent: 'Nominee consent',
}
const SOURCE_LABELS: Record<string, string> = { registry_pan: 'PAN register', registry_gstin: 'GSTIN register', registry_registration: 'Registration register', declared: 'Declared by applicant' }
export const isSource = (key: Col) => key in SOURCE_LABELS
export const colLabel = (key: Col): string => {
  if (key in SOURCE_LABELS) return SOURCE_LABELS[key]
  const [doc, person] = key.split('|')
  return (DOC_LABELS[doc] ?? doc) + (person ? `: ${person}` : '')
}
/** The columns a result uses, documents first, then registers. */
export const columnsOf = (checks: Check[]): { key: Col; label: string; kind: 'document' | 'source' }[] => {
  const keys = [...new Set(checks.flatMap((c) => Object.keys(c.values)))]
  const make = (key: Col) => ({ key, label: colLabel(key), kind: (isSource(key) ? 'source' : 'document') as 'document' | 'source' })
  return [...keys.filter((k) => !isSource(k)), ...keys.filter(isSource)].map(make)
}

export interface Check {
  id: string; group: string; label: string; tag: 'RBI' | 'bank'; status: CheckStatus
  values: Record<Col, string>; similarity?: number; cite: string; why: string
  rule?: { id: string; text: string; approver: string }; modelFlag?: string; retries?: number; partly?: string | null
}

export type Grade = 'verified' | 'review' | 'failed' | 'grey'
export const gradeOf = (s: CheckStatus): Grade => s === 'verified' ? 'verified' : s === 'needs_review' ? 'review' : s === 'not_checked' ? 'grey' : 'failed'
export const STATUS_TEXT: Record<CheckStatus, string> = {
  verified: 'Verified', mismatch: 'Mismatch', invalid: 'Invalid', expired: 'Expired',
  needs_review: 'Needs review', source_unavailable: 'Source unavailable', not_checked: 'Not checked',
}
export const GRADE_CLASS: Record<Grade, string> = {
  verified: 'bg-emerald-50 text-emerald-800 border-emerald-200', review: 'bg-amber-50 text-amber-800 border-amber-200',
  failed: 'bg-red-50 text-red-800 border-red-200', grey: 'bg-gray-100 text-gray-600 border-gray-300',
}
export const counts = (checks: Check[]) => {
  const c = { verified: 0, review: 0, failed: 0, grey: 0 }
  checks.forEach((k) => { c[gradeOf(k.status)]++ })
  return c
}

/** "skipped: DAILY_CAP" and the like, in plain words. */
export const modelStepText = (step: string): string => {
  if (step === 'done') return 'Model step ran.'
  if (step === 'not_run') return 'Model step was not run.'
  const code = step.replace('skipped: ', '')
  const why: Record<string, string> = {
    DAILY_CAP: 'the model\'s daily limit was reached', MODEL_ERROR: 'the model call failed', MODEL_TIMEOUT: 'the model took too long',
    MODEL_REFUSED: 'the model declined', MODEL_BUDGET: 'the request was too large to send',
  }
  return `Model step skipped (${code}): ${why[code] ?? 'see the code'}. The checks above are code results only.`
}
export interface IntakeFlag { code: string; subject: string; documents: string[] }
