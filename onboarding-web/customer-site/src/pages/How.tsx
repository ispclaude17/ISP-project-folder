import { ArrowRight } from 'lucide-react'
import { Banner, Card, H2, Page, PageHead, Section } from '../ui'

const steps = [
  { n: 1, name: 'Intake', who: 'Code', body: 'Reads the text of each uploaded PDF (directly) or photo (with OCR), sorts them by type (application form, PAN card, GST certificate, trade licence, partnership deed, ID) and rejects a missing or unreadable file with a clear reason.' },
  { n: 2, name: 'Verification', who: 'Code', body: 'Checks ID formats and checksums, matches names and addresses across documents and against the registry, and sets a status on every check with a citation.' },
  { n: 3, name: 'Case summary', who: 'Code + AI', body: 'One page for the analyst: risk tier from a fixed rule, failed items first, sources checked. The AI only writes the plain-language wording.' },
  { n: 4, name: 'Analyst decision', who: 'Human', body: 'The analyst acknowledges every flag, then approves, asks for more documents or rejects, and gives a reason.' },
  { n: 5, name: 'Client letter', who: 'Code + AI', body: 'A letter drafted from the signed-off decision. It stays locked until sign-off and never contains internal details.' },
]

const tools: [string, string][] = [
  ['Made-up documents', 'Generated PDFs and photos for several fake businesses. One is clean; others each hide one planted problem.'],
  ['Pretend registry', 'A local lookup standing in for PAN, GSTIN and registration records. It can answer "not found" and "unreachable".'],
  ['Checks written as code', 'PAN and GSTIN format, the GSTIN check digit, the GSTIN containing the PAN, state code, licence expiry, name and address similarity.'],
  ['The Claude model', 'Picks between candidate values on messy text and writes summaries. It only sees data with personal details hidden.'],
]

export default function How() {
  return (
    <>
      <Page>
        <PageHead
          label="How it works"
          title="The task, the steps, and who is in charge"
          intro="When a small business applies for a bank account, staff must check that its documents agree with each other and with official records. This agent does the checking and shows its evidence. It does not decide."
        />

        <Card>
          <H2>The finance task, in plain words</H2>
          <p className="mt-3 text-sm md:text-[15px] text-[#191919]/70 leading-relaxed">
            Opening a business account means confirming the business is real and the papers are consistent: the tax
            number (PAN) on the card must sit inside the GST number, the name and address must match across
            documents, and the licence must still be valid. Today an analyst does this by eye, which is slow. Banks
            lose customers to that delay. The agent does the repetitive comparing, so the analyst only reviews what
            is flagged.
          </p>
        </Card>

        <Section>
          <H2>The five steps</H2>
          <div className="mt-6 flex flex-col md:flex-row md:items-stretch gap-3 md:gap-0">
            {steps.map((s, i) => (
              <div key={s.n} className="flex flex-col md:flex-row md:flex-1 items-stretch">
                <div className={`flex-1 border p-4 ${s.who === 'Human' ? 'bg-[#191919] text-white border-[#191919]' : 'bg-[#F4F3F3] border-gray-200'}`}>
                  <p className={`text-xs ${s.who === 'Human' ? 'text-white/60' : 'text-[#191919]/40'}`}>Step {s.n}</p>
                  <p className="font-medium mt-1">{s.name}</p>
                  <p className={`mt-2 text-[11px] uppercase tracking-wider ${s.who === 'Human' ? 'text-white/70' : 'text-[#191919]/50'}`}>{s.who}</p>
                </div>
                {i < steps.length - 1 && (
                  <div className="flex items-center justify-center px-1 py-1 md:py-0">
                    <ArrowRight className="w-4 h-4 text-gray-400 rotate-90 md:rotate-0" />
                  </div>
                )}
              </div>
            ))}
          </div>
          <p className="mt-3 text-xs text-[#191919]/50">
            Asking for more documents sends the applicant back to Intake and starts a new numbered run. Earlier runs
            stay unchanged.
          </p>
          <div className="mt-6 grid md:grid-cols-5 gap-3">
            {steps.map((s) => (
              <p key={s.n} className="text-sm text-[#191919]/70 leading-relaxed">
                <span className="font-medium text-[#191919]">{s.name}.</span> {s.body}
              </p>
            ))}
          </div>
        </Section>

        <Section>
          <H2>Tools and data it uses</H2>
          <div className="mt-6 grid sm:grid-cols-2 gap-3">
            {tools.map(([t, d]) => (
              <Card key={t}>
                <p className="font-medium">{t}</p>
                <p className="mt-2 text-sm text-[#191919]/70 leading-relaxed">{d}</p>
              </Card>
            ))}
          </div>
          <p className="mt-4 text-sm text-[#191919]/70">Everything runs on made-up data. No real customer records are used.</p>
        </Section>

        <Section>
          <H2>Where a human has to approve</H2>
          <div className="mt-6 grid md:grid-cols-2 gap-3">
            <Card>
              <p className="font-medium">The analyst must</p>
              <ul className="mt-3 space-y-2 text-sm text-[#191919]/70 list-disc pl-5">
                <li>Acknowledge every flagged item before signing off.</li>
                <li>Choose approve, request more documents, or reject, and write a reason.</li>
                <li>Sign off before any letter can be sent.</li>
              </ul>
            </Card>
            <Card>
              <p className="font-medium">The software can never</p>
              <ul className="mt-3 space-y-2 text-sm text-[#191919]/70 list-disc pl-5">
                <li>Let the AI mark a check "verified". Only code sets statuses.</li>
                <li>Let the AI see personal identifiers.</li>
                <li>Make the final decision on a case.</li>
              </ul>
            </Card>
          </div>
          <div className="mt-6"><Banner>See what you would go through as an applicant on the <a className="underline" href="#/intake">Apply page</a>.</Banner></div>
        </Section>
      </Page>
    </>
  )
}
