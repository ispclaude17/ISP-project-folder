import { ReactNode, useEffect, useState } from 'react'
import { runChecks, type Application as App } from '../lib/checks'
import { Fields, getSubmissions, nextRef, saveSubmission, Submission, UploadedFile } from '../lib/store'
import { AuthUser } from '../lib/auth'
import { DocKey, parseDocument } from '../lib/parse'
import { readText } from '../lib/extract'
import { btn, Card, Label, Page, PageHead } from '../ui'

const STATES = ['Gujarat', 'Maharashtra', 'Karnataka', 'Delhi', 'Rajasthan', 'Tamil Nadu']
const EMPTY: Fields = { businessName: '', gstName: '', pan: '', gstin: '', state: 'Gujarat', addressForm: '', addressGst: '', licenceExpiry: '' }

interface Draft { fields: Fields; files: Record<string, UploadedFile>; read: Record<string, [string, string][]> }
const draftKey = (e: string) => 'oc_draft_' + e
const loadDraft = (e: string): Draft => { try { return JSON.parse(localStorage.getItem(draftKey(e)) || '') } catch { return { fields: EMPTY, files: {}, read: {} } } }

const NEEDS: Record<string, string> = {
  licence_expiry: 'a current trade licence',
  address_match: 'proof of your business address',
  gstin_pan: 'a corrected GST certificate',
  gstin_checksum: 'a corrected GST certificate',
  state_code: 'a corrected GST certificate',
  pan_format: 'a clear copy of your PAN card',
  name_match: 'a document that shows your registered business name',
}
const STAGES: [string, number][] = [['Documents received', 0], ['Being checked', 2500], ['With a bank analyst', 6000], ['Decision', Infinity]]
const fmtTime = (t: number) => new Date(t).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const fmtSize = (n: number) => (n > 1e6 ? (n / 1e6).toFixed(1) + ' MB' : Math.max(1, Math.round(n / 1e3)) + ' KB')

const sniff = async (f: File): Promise<'pdf' | 'image' | null> => {
  const b = new Uint8Array(await f.slice(0, 8).arrayBuffer())
  if (b[0] === 0x25 && b[1] === 0x50 && b[2] === 0x44 && b[3] === 0x46) return 'pdf'
  if ((b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) || (b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47)) return 'image'
  return null
}
// shrink a photo so it is quick to send and easy to store
const shrink = (f: File): Promise<string> => new Promise((res, rej) => {
  const url = URL.createObjectURL(f); const img = new Image()
  img.onload = () => {
    const k = Math.min(1, 900 / Math.max(img.width, img.height))
    const c = document.createElement('canvas'); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k)
    c.getContext('2d')!.drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(url); res(c.toDataURL('image/jpeg', 0.72))
  }
  img.onerror = () => { URL.revokeObjectURL(url); rej(new Error('bad image')) }
  img.src = url
})

interface DocDef { key: DocKey; title: string; what: string; format: ReactNode }
const DEFS: DocDef[] = [
  { key: 'form', title: 'Application form', what: 'The signed application form for your business current account. We read your business name, registered address and state from it.',
    format: <>Lines such as <span className="font-mono">Business name: Shree Ganesh Traders Private Limited</span>, <span className="font-mono">State: Gujarat</span> and <span className="font-mono">Registered address: 14, Ashram Road, Ahmedabad, Gujarat 380009</span>.</> },
  { key: 'pan', title: 'Business PAN card', what: 'The PAN card issued to your business by the Income Tax Department. We read the PAN.',
    format: <>A 10-character PAN: 5 letters, 4 digits, 1 letter, for example <span className="font-mono">ABCDE1234F</span>.</> },
  { key: 'gst', title: 'GST registration certificate', what: 'Your GST registration certificate. We read the GSTIN, the legal name and the address of your place of business.',
    format: <>A 15-character GSTIN: 2-digit state code, your PAN, one digit, the letter Z and a check character, for example <span className="font-mono">24ABCDE1234F1Z6</span>. Also a legal name and a principal place of business.</> },
  { key: 'licence', title: 'Trade licence', what: 'The licence to trade issued by your municipal authority. It must still be valid. We read the expiry date.',
    format: <>A line such as <span className="font-mono">Valid until: 2027-08-31</span> (dates like 31/08/2027 or 31 Aug 2027 also work).</> },
]

function Section({ n, def, up, read, busy, error, onPick }: {
  n: number; def: DocDef; up?: UploadedFile; read?: [string, string][]; busy?: string; error?: string
  onPick: (f: File | undefined) => void
}) {
  return (
    <Card className="grid gap-4">
      <div>
        <p className="text-xs text-[#191919]/40">Step {n}</p>
        <h3 className="font-medium text-lg">{def.title}</h3>
        <p className="mt-1 text-sm text-[#191919]/70 leading-relaxed">{def.what}</p>
      </div>
      <div className="bg-[#F4F3F3] px-4 py-3 text-[13px] text-[#191919]/80 leading-relaxed"><span className="text-[11px] uppercase tracking-wider text-[#191919]/50 block mb-1">What the document should show</span>{def.format}</div>
      <div className="flex flex-wrap items-center gap-3">
        <label className={`px-4 py-2 inline-block text-sm ${busy ? 'opacity-40 pointer-events-none' : 'cursor-pointer'} ${up ? 'bg-[#F4F3F3] hover:bg-[#eaeaea] transition-all duration-200' : btn}`}>
          {up ? 'Replace file' : 'Upload PDF or photo'}
          <input type="file" accept="application/pdf,image/jpeg,image/png,.pdf,.jpg,.jpeg,.png" className="hidden" onChange={(e) => { onPick(e.target.files?.[0]); e.target.value = '' }} />
        </label>
        {up?.preview && <img src={up.preview} alt="" className="h-12 w-12 object-cover border border-gray-200" />}
        <span className={`text-[13px] ${busy ? 'text-[#191919]/70' : up ? 'text-emerald-800' : 'text-[#191919]/40'}`}>{busy ?? (up ? `${up.name} (${up.size})` : 'PDF, JPG or PNG. For a photo, keep all four corners in view and the text sharp.')}</span>
      </div>
      {error && <p className="text-sm text-red-700">{error}</p>}
      {read && read.length > 0 && !busy && (
        <div className="border border-gray-200 px-4 py-3 text-sm">
          <p className="text-[11px] uppercase tracking-wider text-[#191919]/50 mb-2">What we read from this document</p>
          <dl className="grid gap-1">{read.map(([k, v]) => <div key={k} className="grid grid-cols-3 gap-3"><dt className="text-[#191919]/50">{k}</dt><dd className="col-span-2 font-mono text-[13px] break-words">{v}</dd></div>)}</dl>
          <p className="mt-2 text-xs text-[#191919]/40">Not right? Replace the file with a clearer copy.</p>
        </div>
      )}
    </Card>
  )
}

export default function Apply({ user }: { user: AuthUser | null }) {
  if (!user)
    return (
      <Page>
        <PageHead label="Apply" title="Open a business account" intro="Log in or create an account to start your application and upload your documents." />
        <a href="#/login" className={`inline-block px-6 py-3 ${btn}`}>Log in to continue</a>
      </Page>
    )
  return <Application key={user.email} user={user} />
}

function Application({ user }: { user: AuthUser }) {
  const [draft, setDraft] = useState<Draft>(() => loadDraft(user.email))
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState<Record<string, string>>({})
  const [now, setNow] = useState(Date.now())
  const [sub, setSub] = useState<Submission | undefined>(() => getSubmissions().filter((s) => s.email === user.email).pop())
  const [fresh, setFresh] = useState(false)

  useEffect(() => {
    const t = setInterval(() => {
      setNow(Date.now())
      setSub(getSubmissions().filter((s) => s.email === user.email).pop())
    }, 800)
    return () => clearInterval(t)
  }, [user.email])

  const f = draft.fields
  const fail = (key: string, msg: string) => setErrors((e) => ({ ...e, [key]: msg }))
  const pick = async (key: DocKey, file: File | undefined) => {
    if (!file) return
    setErrors((e) => ({ ...e, [key]: '' }))
    const kind = await sniff(file)
    if (!kind) return fail(key, `We could not open "${file.name}". Please upload a PDF, JPG or PNG.`)
    let preview: string | undefined
    if (kind === 'image') {
      try { preview = await shrink(file) } catch { return fail(key, `"${file.name}" looks damaged. Please take the photo again.`) }
    }
    setBusy((b) => ({ ...b, [key]: kind === 'image' ? 'Reading the text in your photo (the first time can take a little while)...' : 'Reading your PDF...' }))
    try {
      const text = await readText(file, kind, (p) => setBusy((b) => ({ ...b, [key]: `Reading the text in your photo... ${Math.round(p * 100)}%` })))
      if (!text.trim()) return fail(key, 'This PDF has no readable text, so it looks like a scan. Please upload it as a JPG or PNG photo instead.')
      const parsed = parseDocument(key, text)
      if (parsed.missing.length > 0)
        return fail(key, `We could not find the ${parsed.missing.join(', ').toLowerCase()} on this document. Please upload a clearer copy, or check that it is the right document.`)
      const d: Draft = {
        fields: { ...draft.fields, ...parsed.values },
        files: { ...draft.files, [key]: { name: file.name, size: fmtSize(file.size), kind, preview } },
        read: { ...draft.read, [key]: parsed.shown },
      }
      setDraft(d); localStorage.setItem(draftKey(user.email), JSON.stringify(d))
    } catch {
      fail(key, 'We could not read this file. Check your internet connection and try again, or upload a PDF.')
    } finally {
      setBusy((b) => ({ ...b, [key]: '' }))
    }
  }

  const missing = DEFS.filter((d) => !draft.files[d.key]).map((d) => d.title.toLowerCase())

  const submit = () => {
    const s: Submission = { id: 'sub-' + Date.now(), ref: nextRef(), email: user.email, submittedAt: Date.now(), fields: f, files: draft.files }
    saveSubmission(s); setSub(s); setFresh(false)
    localStorage.removeItem(draftKey(user.email)); setDraft({ fields: EMPTY, files: {}, read: {} })
  }

  // ---- submitted view
  if (sub && !fresh) {
    const elapsed = now - sub.submittedAt
    const decided = !!sub.decision
    const stage = decided ? 3 : STAGES.reduce((s, [, at], i) => (i < 3 && elapsed >= at ? i : s), 0)
    const app: App = { id: sub.id, label: '', story: '', expected: 'review', ...sub.fields }
    const bad = runChecks(app).find((r) => r.status !== 'verified')
    const d = sub.decision
    return (
      <Page>
        <PageHead label={`Application ${sub.ref}`} title={sub.fields.businessName} intro="We check your documents against each other, then a person at the bank reviews your application and writes to you." />
        <div className="grid gap-6">
          <ol className="grid sm:grid-cols-4 gap-2">
            {STAGES.map(([s, at], i) => (
              <li key={s} className={`px-4 py-3 text-sm transition-all duration-200 ${i <= stage ? 'bg-[#191919] text-white' : 'bg-[#F4F3F3] text-[#191919]/50'}`}>
                <p>{s}</p>
                <p className={`text-xs mt-1 ${i <= stage ? 'text-white/60' : 'text-transparent'}`}>{i <= stage ? (i === 3 ? d?.at : fmtTime(sub.submittedAt + at)) : '-'}</p>
              </li>
            ))}
          </ol>
          {!decided ? (
            <Card className="text-sm text-[#191919]/70 leading-relaxed">
              {stage < 2 ? 'We are checking your documents against each other. This usually takes a moment.' : 'Your application is with a bank analyst. We will write to you as soon as there is a decision. You do not need to do anything.'}
            </Card>
          ) : (
            <Card className="text-sm text-[#191919]/80 leading-relaxed">
              <p className="text-xs text-[#191919]/40">{d!.at} · Reference {sub.ref}</p>
              <p className="mt-3">Dear {sub.fields.businessName},</p>
              <p className="mt-3">
                {d!.decision === 'approve' && 'Thank you for applying. We are pleased to confirm that your business account application has been approved. Your account details will follow in a separate message.'}
                {d!.decision === 'more' && `Thank you for applying. To continue, we need ${bad ? NEEDS[bad.id] ?? 'an additional document' : 'an additional document'}. Please upload it and we will start a new review. Your earlier submission stays on record.`}
                {d!.decision === 'reject' && 'Thank you for applying. After careful review, we are unable to open an account for your business at this time.'}
              </p>
              <p className="mt-3">Yours sincerely,<br />Business Onboarding Team</p>
            </Card>
          )}
          {(decided) && <div><button className="text-sm underline" onClick={() => setFresh(true)}>Start a new application</button></div>}
        </div>
      </Page>
    )
  }

  // ---- form view
  const done = DEFS.filter((d) => draft.files[d.key]).length
  return (
    <Page>
      <PageHead label="Apply" title="Open a business account" intro="Upload your four documents. We read the details straight from them, so there is nothing to type. Your progress is saved as you go." />
      <div className="grid gap-6">
        <div>
          <Label>{done} of 4 documents uploaded and read</Label>
          <div className="mt-3 h-1.5 bg-[#F4F3F3]"><div className="h-full bg-[#191919] transition-all duration-200" style={{ width: `${(done / 4) * 100}%` }} /></div>
        </div>
        {DEFS.map((d, i) => (
          <Section key={d.key} n={i + 1} def={d} up={draft.files[d.key]} read={draft.read[d.key]} busy={busy[d.key] || undefined} error={errors[d.key]} onPick={(x) => pick(d.key, x)} />
        ))}
        <div className="flex flex-wrap items-center gap-4">
          <button className={`px-6 py-3 ${btn}`} disabled={missing.length > 0 || Object.values(busy).some(Boolean)} onClick={submit}>Submit application</button>
          {missing.length > 0 && <span className="text-xs text-[#191919]/50">Still needed: {missing.join(', ')}.</span>}
        </div>
        <p className="text-xs text-[#191919]/40">Text is read inside your browser. Photos are shrunk and sent with your application so the bank can see them. PDFs are not sent.</p>
      </div>
    </Page>
  )
}
