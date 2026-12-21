import { Application, makeGstin } from './checks'

const A = {
  ahd: '14, Ashram Road, Ahmedabad, Gujarat 380009',
  mum: '22, Linking Road, Mumbai, Maharashtra 400050',
  pune: '5, FC Road, Pune, Maharashtra 411004',
  jai: '31, MI Road, Jaipur, Rajasthan 302001',
  che: '7, Anna Salai, Chennai, Tamil Nadu 600002',
  sur: '18, Ring Road, Surat, Gujarat 395002',
  del: '9, Nehru Place, New Delhi, Delhi 110019',
  vad: '40, Alkapuri, Vadodara, Gujarat 390007',
}

interface Seed {
  n: number; name: string; gst?: string; pan: string; code: string; state: string
  addr: string; addrGst?: string; lic?: string; expected: Application['expected']
  gstinPan?: string; officer: string; submitted: string; closed?: Application['closed']
}

const seeds: Seed[] = [
  { n: 181, name: 'Shree Ganesh Traders Pvt Ltd', gst: 'Shree Ganesh Traders Private Limited', pan: 'ABCDE1234F', code: '24', state: 'Gujarat', addr: A.ahd, expected: 'verified', officer: 'R. Iyer', submitted: '16 Dec 2026' },
  { n: 182, name: 'Kaveri Textiles LLP', pan: 'KLMNO5678P', code: '27', state: 'Maharashtra', addr: A.mum, lic: '2026-03-31', expected: 'failed', officer: 'R. Iyer', submitted: '16 Dec 2026' },
  { n: 183, name: 'Anand Spices & Co', pan: 'PQRST9012U', code: '29', state: 'Karnataka', addr: '8, MG Road, Bengaluru, Karnataka 560001', addrGst: '91, Station Road, Mysuru, Karnataka 570001', expected: 'failed', officer: 'S. Menon', submitted: '16 Dec 2026' },
  { n: 184, name: 'Shri Laxmi Foods Pvt Ltd', gst: 'Shree Laxmi Food Private Limited', pan: 'FGHIJ3456K', code: '24', state: 'Gujarat', addr: A.ahd, expected: 'review', officer: 'S. Menon', submitted: '17 Dec 2026' },
  { n: 185, name: 'Shri Balaji Traders', gst: 'Shree Balaji Traders', pan: 'BCDEF2345G', code: '08', state: 'Rajasthan', addr: A.jai, expected: 'review', officer: 'R. Iyer', submitted: '17 Dec 2026' },
  { n: 186, name: 'Sri Sai Enterprises', gst: 'Shree Sai Enterprises', pan: 'CDEFG3456H', code: '33', state: 'Tamil Nadu', addr: A.che, expected: 'review', officer: 'A. Nair', submitted: '17 Dec 2026' },
  { n: 187, name: 'Patel & Sons Trading', gst: 'Patel and Sons Trading', pan: 'DEFGH4567J', code: '24', state: 'Gujarat', addr: A.sur, expected: 'review', officer: 'A. Nair', submitted: '17 Dec 2026' },
  { n: 188, name: 'Mehta Brothers Co', gst: 'Mehta Brothers Company', pan: 'EFGHJ5678K', code: '27', state: 'Maharashtra', addr: A.pune, expected: 'review', officer: 'S. Menon', submitted: '18 Dec 2026' },
  { n: 189, name: 'Metro Auto Parts', pan: 'UVWXY7890Z', gstinPan: 'ZZZZZ0000Z', code: '27', state: 'Maharashtra', addr: A.pune, expected: 'failed', officer: 'R. Iyer', submitted: '18 Dec 2026' },
  { n: 190, name: 'Singh Logistics Pvt Ltd', pan: 'FGHJK6789L', code: '07', state: 'Delhi', addr: A.del, expected: 'verified', officer: 'A. Nair', submitted: '18 Dec 2026' },
  {
    n: 176, name: 'Shree Krishna Traders', gst: 'Shri Krishna Traders', pan: 'GHJKL7890M', code: '24', state: 'Gujarat', addr: A.vad, expected: 'review', officer: 'S. Menon', submitted: '9 Dec 2026',
    closed: { decision: 'reject', reason: 'The GST certificate belongs to a separate firm with a similar name at another address. Not the applicant.', by: 'P. Shah', at: '11 Dec 2026' },
  },
  {
    n: 177, name: 'Deccan Hardware LLP', pan: 'HJKLM8901N', code: '29', state: 'Karnataka', addr: '60, Residency Road, Bengaluru, Karnataka 560025', expected: 'verified', officer: 'A. Nair', submitted: '10 Dec 2026',
    closed: { decision: 'approve', reason: 'All checks verified. Documents consistent.', by: 'P. Shah', at: '11 Dec 2026' },
  },
]

export const SAMPLES: Application[] = seeds.map((s) => ({
  id: `ONB-26-0${s.n}`,
  ref: `ONB-26-0${s.n}`,
  label: s.name,
  story: '',
  expected: s.expected,
  businessName: s.name,
  gstName: s.gst ?? s.name,
  pan: s.pan,
  gstin: makeGstin(s.code, s.gstinPan ?? s.pan),
  state: s.state,
  addressForm: s.addr,
  addressGst: s.addrGst ?? s.addr,
  licenceExpiry: s.lic ?? '2027-08-31',
  submitted: s.submitted,
  officer: s.officer,
  closed: s.closed,
}))

import { getSubmissions } from './store'

// Cases customers have submitted (newest first). The built-in sample cases are only used by the Trust page.
export function allCases(): Application[] {
  const subs: Application[] = getSubmissions()
    .sort((a, b) => b.submittedAt - a.submittedAt)
    .map((s) => ({
      id: s.id, ref: s.ref, label: s.fields.businessName, story: '', expected: 'review' as const,
      ...s.fields,
      submitted: new Date(s.submittedAt).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }),
      officer: 'Online',
      closed: s.decision,
    }))
  return subs
}
export const isSubmission = (id: string) => id.startsWith('sub-')
