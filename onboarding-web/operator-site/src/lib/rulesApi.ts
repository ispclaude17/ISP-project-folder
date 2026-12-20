import { supabase } from './supabase'

export const API = (import.meta.env.VITE_VERIFICATION_API_URL as string | undefined) ?? ''

export interface RuleRow {
  id: string; type: string; find_text: string; replace_text: string; field_kind: 'name' | 'address' | 'either'; business_type: string | null
  status: 'pending' | 'approved' | 'off' | 'rejected'; approver: string; approver_ids: string[]; cases: number; reason: string
}
export interface VersionRow { number: number; action: 'approve' | 'edit' | 'switch_off'; rule_id: string; who: string; at: string; why: string }
export interface ReplayItem { run_id: string; check_id: string; before: string; after: string }
export interface Replay { moved: ReplayItem[]; other_changes: ReplayItem[]; planted_total: number; planted_caught: number; blocked: boolean; reasons: string[] }

/** Risk is set by the server's code; this mirrors it only to label the screen. */
export const riskOf = (r: Pick<RuleRow, 'type' | 'field_kind' | 'business_type'>) =>
  (['low', 'medium', 'high'] as const)[Math.min(2, Number(r.field_kind === 'either') + Number(r.business_type === null) + Number(r.type === 'word_order'))]

export async function loadRules(): Promise<{ rules: RuleRow[]; versions: VersionRow[] }> {
  if (!supabase) return { rules: [], versions: [] }
  const [rules, versions] = await Promise.all([
    supabase.from('verification_rules').select('*').order('created_at'),
    supabase.from('verification_rule_versions').select('number,action,rule_id,who,at,why').order('number', { ascending: false }),
  ])
  if (rules.error) throw new Error(rules.error.message)
  if (versions.error) throw new Error(versions.error.message)
  return { rules: rules.data as RuleRow[], versions: versions.data as VersionRow[] }
}

/** Calls the rules API with the signed-in staff member's own token; the server checks the role. */
export async function rulesCall<T>(action: string, body: Record<string, unknown> = {}): Promise<T> {
  if (!API) throw new Error('The rules service address is not set. Set VITE_VERIFICATION_API_URL for this site.')
  const token = (await supabase?.auth.getSession())?.data.session?.access_token
  if (!token) throw new Error('Please sign in again.')
  const reply = await fetch(`${API}/api/rules?action=${action}`, { method: 'POST', headers: { 'content-type': 'application/json', authorization: `Bearer ${token}` }, body: JSON.stringify(body) })
  const data = await reply.json().catch(() => ({}))
  if (!reply.ok) throw new Error(data.error ?? 'The rules service is not available right now.')
  return data as T
}
