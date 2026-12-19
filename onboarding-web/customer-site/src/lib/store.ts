import { supabase } from './supabase'

// Shared submission store. Both sites read and write the same key, so an application
// submitted on the customer site shows up on the operator site (and the decision flows back).
// With Supabase keys set, submissions live in a shared table so any device sees them.
// Without keys it falls back to this browser's storage (only visible to pages on the same origin).
export interface Fields {
  businessName: string; gstName: string; pan: string; gstin: string; state: string
  addressForm: string; addressGst: string; licenceExpiry: string
}
export interface UploadedFile { name: string; size: string; kind: 'pdf' | 'image'; preview?: string }
export interface Decision { decision: 'approve' | 'more' | 'reject'; reason: string; by: string; at: string }
export interface Submission {
  id: string; ref: string; email: string; submittedAt: number
  fields: Fields; files: Record<string, UploadedFile | string>; decision?: Decision
}

const KEY = 'oc_submissions'
const readLocal = (): Submission[] => {
  try { return JSON.parse(localStorage.getItem(KEY) || '[]') } catch { return [] }
}
let cache: Submission[] = readLocal()

export async function refresh() {
  if (!supabase) { cache = readLocal(); return }
  const { data } = await supabase.from('submissions').select('data')
  if (data) cache = data.map((r: { data: Submission }) => r.data)
}
refresh()
setInterval(refresh, 1500)

export const getSubmissions = (): Submission[] => (supabase ? cache : readLocal())

export function saveSubmission(s: Submission) {
  cache = [...cache.filter((x) => x.id !== s.id), s]
  if (supabase) {
    supabase.from('submissions').upsert({ id: s.id, data: s, updated_at: new Date().toISOString() }).then(() => {})
  } else {
    localStorage.setItem(KEY, JSON.stringify(cache))
  }
}
export const nextRef = () => 'ONB-26-0' + (200 + getSubmissions().length + 1)
