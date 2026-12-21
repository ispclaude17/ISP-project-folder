import { supabase } from './supabase'

// Where the Python agent runs. Empty means the same site (Vercel serves /api/*).
const API = (import.meta.env.VITE_INTAKE_API_URL as string | undefined) ?? ''

export interface Waiver { code: string; text: string }
export interface Requirement {
  id: string; label: string; tag: 'RBI' | 'bank'; status: string; detail: string
  slots: string[]; needs: number; waivers: Waiver[]
}
export interface Summary {
  requirements: Requirement[]; slot_labels: Record<string, string>
  missing: { id: string; label: string; tag: string }[]
  complete: boolean; flags: { code: string; text: string }[]
  refused_declarations: { requirement_id: string; reason: string }[]
  status?: string; run?: number
  decision?: { decision: 'approve' | 'more' | 'reject'; reason: string; by: string; auto: boolean; run: number; at: string }
}
export interface UploadResult extends Summary {
  status: 'added' | 'replaced' | 'already_uploaded' | 'error'
  slot: string; error: { code: string; message: string; page: number | null } | null
}
/** What the sorter did with one dropped file: placed in a slot, left unsorted, or not needed for this kind of business. */
export interface SortResult extends Omit<Summary, 'status'> {
  outcome: 'placed' | 'unsorted' | 'not_needed' | 'error'
  status: UploadResult['status'] | null; slot: string | null; document_type: string | null; suggested_person: string | null
  error: UploadResult['error']
}
export interface Person { name: string; role: string }
export interface CaseRow {
  id: string; business_type: string; business_name: string; contact_email?: string; people: Person[]
  not_applicable: { requirement_id: string; reason: string }[]; run: number
}

export const BUSINESS_TYPES: [string, string][] = [
  ['proprietorship', 'Sole proprietorship'], ['partnership', 'Partnership firm'], ['llp', 'Limited liability partnership (LLP)'],
  ['private_limited', 'Private limited company'], ['opc', 'One person company (OPC)'],
]
export const ROLES: Record<string, string[]> = {
  proprietorship: ['proprietor'], partnership: ['partner'], llp: ['designated partner'],
  private_limited: ['director'], opc: ['director'],
}

async function token(): Promise<string> {
  const { data } = await supabase!.auth.getSession()
  if (!data.session) throw new Error('Please log in again.')
  return data.session.access_token
}

async function call<T>(action: 'upload' | 'status' | 'submit', body: object): Promise<T> {
  const res = await fetch(`${API}/api/${action}`, {
    method: 'POST', headers: { 'content-type': 'application/json', authorization: `Bearer ${await token()}` }, body: JSON.stringify(body),
  })
  const data = await res.json().catch(() => ({}))
  if (!res.ok) throw new Error(data.error || 'Something went wrong. Please try again.')
  return data as T
}

export const status = (caseId: string) => call<Summary>('status', { case_id: caseId })
export const submit = (caseId: string) => call<Summary & { code?: string }>('submit', { case_id: caseId })

const safe = (s: string) => s.replace(/[^a-zA-Z0-9]+/g, '_').slice(0, 60)

export async function uploadFile(caseId: string, slot: string, file: File): Promise<UploadResult> {
  const path = `${caseId}/${safe(slot)}/${Date.now()}-${safe(file.name.replace(/\.[^.]+$/, ''))}${file.name.match(/\.[^.]+$/)?.[0] ?? ''}`
  const put = await supabase!.storage.from('intake-files').upload(path, file, { upsert: false })
  if (put.error) throw new Error('Could not store the file: ' + put.error.message)
  return call<UploadResult>('upload', { case_id: caseId, slot, file_path: path, file_name: file.name })
}

/** Drop a file with no label: the agent works out what it is and where it belongs. */
export async function sortFile(caseId: string, file: File): Promise<SortResult> {
  const path = `${caseId}/dropped/${Date.now()}-${Math.random().toString(36).slice(2, 7)}-${safe(file.name.replace(/\.[^.]+$/, ''))}${file.name.match(/\.[^.]+$/)?.[0] ?? ''}`
  const put = await supabase!.storage.from('intake-files').upload(path, file, { upsert: false })
  if (put.error) throw new Error('Could not store the file: ' + put.error.message)
  return call<SortResult>('upload', { case_id: caseId, file_path: path, file_name: file.name })
}

export async function listCases(): Promise<CaseRow[]> {
  const { data, error } = await supabase!.from('intake_cases').select('*').order('created_at', { ascending: false })
  if (error) throw new Error(error.message)
  return data as CaseRow[]
}
export const isEmail = (v: string) => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(v.trim())
export async function createCase(type: string, name: string, people: Person[], email: string): Promise<CaseRow> {
  if (!isEmail(email)) throw new Error('Please enter a valid email address.')
  const { data, error } = await supabase!.from('intake_cases').insert({ business_type: type, business_name: name, people, contact_email: email.trim() }).select().single()
  if (error) throw new Error(error.message)
  return data as CaseRow
}
export async function setNotApplicable(caseId: string, list: CaseRow['not_applicable']): Promise<void> {
  const { error } = await supabase!.from('intake_cases').update({ not_applicable: list }).eq('id', caseId)
  if (error) throw new Error(error.message)
}

export interface LetterNote { outcome: 'approve' | 'more' | 'reject'; status: string; sent_at: string | null }
/** The applicant's own emails about a case (row-level security shows only theirs). Only the ones really sent are mentioned to them. */
export async function sentLetters(caseId: string): Promise<LetterNote[]> {
  const { data, error } = await supabase!.from('letters').select('outcome,status,sent_at').eq('case_id', caseId).eq('status', 'sent').order('created_at', { ascending: false })
  if (error) return []
  return data as LetterNote[]
}
