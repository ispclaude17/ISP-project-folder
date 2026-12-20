import { supabase } from './supabase'
import type { Check, CheckStatus, DecisionKind, DecisionRow, IntakeFlag, LetterRow, Tier } from './verification'
import { API } from './rulesApi'
import { gradeOf } from './verification'

export interface RunRow { id: string; case_id: string; run: number; attempt: number; as_of: string; business_name: string; business_type: string; created_at: string; model_step: string; flags: IntakeFlag[]; rule_set_version: number; contact_email?: string; tier: Tier; tier_reasons: string[] }
interface Cite { kind: string; source: string; page: number | null; record_id: string | null; quote: string | null }
interface CheckRow {
  check_id: string; group_name: string; label: string; tag: 'RBI' | 'bank'; status: CheckStatus; why: string
  values: Record<string, string>; similarity: number | null; citations: Cite[]; partly: string | null; retries: number; model_flag: string | null; applied_rules: { id: string; text: string; approver: string }[]
}

const citeText = (c: Cite) => (c.kind === 'registry' ? `${c.source.replace('registry_', '').toUpperCase()} register${c.record_id ? `, record ${c.record_id}` : ''}` : `${c.source.replace('|', ': ')}${c.page ? `, page ${c.page}` : ''}`)

export async function listRuns(): Promise<RunRow[]> {
  if (!supabase) return []
  const { data, error } = await supabase.from('verification_runs').select('*').order('created_at', { ascending: false })
  if (error) return []
  return data as RunRow[]
}

export async function loadChecks(runId: string): Promise<Check[]> {
  if (!supabase) return []
  const { data, error } = await supabase.from('verification_checks').select('*').eq('run_id', runId).order('position')
  if (error) throw new Error(error.message)
  return (data as CheckRow[]).map((r) => ({
    id: r.check_id, group: r.group_name, label: r.label, tag: r.tag, status: r.status, why: r.why, values: r.values ?? {},
    similarity: r.similarity ?? undefined, cite: (r.citations ?? []).map(citeText).join('; '), partly: r.partly,
    retries: r.retries ?? 0, modelFlag: r.model_flag ?? undefined, rule: r.applied_rules?.[0] && { id: r.applied_rules.map((a) => a.id).join(', '), text: r.applied_rules.map((a) => a.text).join('; '), approver: [...new Set(r.applied_rules.map((a) => a.approver))].join('; ') },
  }))
}

export const worstGrade = (checks: { status: CheckStatus }[]) => {
  const g = checks.map((c) => gradeOf(c.status))
  return g.includes('failed') ? 'failed' : g.includes('review') ? 'review' : 'verified'
}

export async function loadDecisions(): Promise<DecisionRow[]> {
  if (!supabase) return []
  const { data, error } = await supabase.from('verification_decisions').select('*').order('created_at', { ascending: true })
  if (error) return []
  return data as DecisionRow[]
}

/** The latest decision for each case and run, oldest first inside. */
export const currentDecisions = (rows: DecisionRow[]): Record<string, DecisionRow> => {
  const out: Record<string, DecisionRow> = {}
  rows.forEach((d) => { out[`${d.case_id}:${d.run}`] = d })
  return out
}

/** Records an operator's decision through the staff-only API. The server checks the role and the rules. */
export async function decide(caseId: string, run: number, decision: DecisionKind, reason: string): Promise<void> {
  if (!API) throw new Error('The decision service address is not set. Set VITE_VERIFICATION_API_URL for this site.')
  const token = (await supabase?.auth.getSession())?.data.session?.access_token
  if (!token) throw new Error('Please sign in again.')
  const reply = await fetch(`${API}/api/decide`, { method: 'POST', headers: { 'content-type': 'application/json', authorization: `Bearer ${token}` }, body: JSON.stringify({ case_id: caseId, run, decision, reason }) })
  const data = await reply.json().catch(() => ({}))
  if (!reply.ok) throw new Error(data.error ?? 'The decision service is not available right now.')
}

/** The Letters (emails to the applicant) for a case, oldest first. Staff can read all of them. */
export async function loadLetters(caseId: string): Promise<LetterRow[]> {
  if (!supabase) return []
  const { data, error } = await supabase.from('letters').select('id,case_id,run,outcome,to_email,subject,body_text,replaces,status,created_at,attempts,last_error,sent_at,wording,wording_note').eq('case_id', caseId).order('created_at', { ascending: true })
  if (error) return []
  return data as LetterRow[]
}

/** Send an email to the applicant again (the same Letter, not a new decision), or send any that are waiting. Analysts only; the server checks. */
export async function lettersCall(action: 'resend' | 'flush', body: Record<string, unknown> = {}): Promise<Record<string, unknown>> {
  if (!API) throw new Error('The email service address is not set. Set VITE_VERIFICATION_API_URL for this site.')
  const token = (await supabase?.auth.getSession())?.data.session?.access_token
  if (!token) throw new Error('Please sign in again.')
  const reply = await fetch(`${API}/api/letters?action=${action}`, { method: 'POST', headers: { 'content-type': 'application/json', authorization: `Bearer ${token}` }, body: JSON.stringify(body) })
  const data = await reply.json().catch(() => ({}))
  if (!reply.ok) throw new Error(data.error ?? 'The email service is not available right now.')
  return data
}
