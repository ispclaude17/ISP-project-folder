import { supabase } from './supabase'
import type { Check, CheckStatus, IntakeFlag } from './verification'
import { gradeOf } from './verification'

export interface RunRow { id: string; case_id: string; run: number; attempt: number; as_of: string; business_name: string; business_type: string; created_at: string; model_step: string; flags: IntakeFlag[]; rule_set_version: number }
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
