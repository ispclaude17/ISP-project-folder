import { ArrowRight } from 'lucide-react'
import { Banner, Card, H2, Page, PageHead, Section } from '../ui'

const steps = [
  { n: 1, name: 'Intake', who: 'Code', body: 'The applicant says what kind of business it is and uploads each document. Every file is read, sorted by type (PAN card, GST certificate, deed or incorporation papers, address proof, ID) and a missing or unreadable file is rejected straight away with a clear reason.' },
  { n: 2, name: 'Verification', who: 'Code', body: 'Checks ID formats and checksums, matches names and addresses across documents and against the registry, and sets a status on every check with a citation.' },
  { n: 3, name: 'Risk tier', who: 'Code', body: 'The worst finding sets one of four tiers: verified, low, medium or high. A fixed rule in code sets it, never the AI.' },
  { n: 4, name: 'Decision', who: 'Agent + Human', body: 'The agent approves verified and low-risk applications, or asks for a document when a difference is too big. Medium and high-risk cases wait for an operator, who approves, asks for more documents or rejects, with a written reason.' },
  { n: 5, name: 'Email to the applicant', who: 'Code + AI', body: 'Every decision sends the applicant one email with the outcome and the reason. It never contains internal details such as the risk tier or the checks.' },
]

const tools: [string, string][] = [
  ['Checks written as code', 'PAN and GSTIN format, the GSTIN check digit, the GSTIN containing the PAN, state code, PAN holder type, company identity number format, licence and ID expiry, name and address similarity.'],
  ['Registry look-ups', 'PAN, GSTIN and registration numbers are looked up in a register. A number that is not found, or a name that does not match, is a finding.'],
  ['The Claude model', 'Helps read messy scans, suggests rule changes for an analyst to accept, and words the emails. It only sees data with personal details hidden. If it is switched off, built-in readers and fixed email wording take over.'],
  ['Five business types', 'Sole proprietorships, partnership firms, LLPs, private limited companies and one-person companies, each with its own list of required documents.'],
]

export default function How() {
  return (
    <>
      <Page>
        <PageHead
          label="How it works"
          title="The task, the steps, and who decides"
          intro="When a small business applies for a bank account, staff must check that its documents agree with each other and with official records. The agent does the checking, shows its evidence, and decides the clear cases itself. Anything risky goes to a person."
        />

        <Card>
          <H2>The finance task, in plain words</H2>
          <p className="mt-3 text-sm md:text-[15px] text-[#191919]/70 leading-relaxed">
            Opening a business account means confirming the business is real and the papers are consistent: the tax
            number (PAN) on the card must sit inside the GST number, the name and address must match across
            documents, and the licence must still be valid. Today an analyst does this by eye, which is slow. Banks
            lose customers to that delay. The agent does the repetitive comparing and approves the clean cases, so the analysts
            only review what is flagged.
          </p>
        </Card>

        <Section>
          <H2>The five steps</H2>
          <div className="mt-6 flex flex-col md:flex-row md:items-stretch gap-3 md:gap-0">
            {steps.map((s, i) => (
              <div key={s.n} className="flex flex-col md:flex-row md:flex-1 items-stretch">
                <div className={`flex-1 border p-4 ${s.who.includes('Human') ? 'bg-[#191919] text-white border-[#191919]' : 'bg-[#F4F3F3] border-gray-200'}`}>
                  <p className={`text-xs ${s.who.includes('Human') ? 'text-white/60' : 'text-[#191919]/40'}`}>Step {s.n}</p>
                  <p className="font-medium mt-1">{s.name}</p>
                  <p className={`mt-2 text-[11px] uppercase tracking-wider ${s.who.includes('Human') ? 'text-white/70' : 'text-[#191919]/50'}`}>{s.who}</p>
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
            stay unchanged. An operator can also reopen an automatic decision.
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
        </Section>

        <Section>
          <H2>Who decides what</H2>
          <div className="mt-6 grid md:grid-cols-2 gap-3">
            <Card>
              <p className="font-medium">The agent can</p>
              <ul className="mt-3 space-y-2 text-sm text-[#191919]/70 list-disc pl-5">
                <li>Approve a verified application, or a low-risk one where any name or address difference is small.</li>
                <li>Ask the applicant for a document when a difference is too big to approve.</li>
                <li>Send the applicant the email for each decision.</li>
              </ul>
            </Card>
            <Card>
              <p className="font-medium">Only a person can</p>
              <ul className="mt-3 space-y-2 text-sm text-[#191919]/70 list-disc pl-5">
                <li>Decide a medium or high-risk application: approve, ask for more documents, or reject.</li>
                <li>Reject anything. The agent never rejects.</li>
                <li>Change or reopen a decision, with a written reason.</li>
              </ul>
              <p className="mt-3 text-sm text-[#191919]/70">The AI can never mark a check verified, set a tier, or see personal identifiers. Only code does.</p>
            </Card>
          </div>
          <div className="mt-6"><Banner>See what you would go through as an applicant on the <a className="underline" href="#/intake">Apply page</a>.</Banner></div>
        </Section>
      </Page>
    </>
  )
}
