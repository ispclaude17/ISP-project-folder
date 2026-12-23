import { SAMPLES } from '../lib/samples'
import { overall, runChecks } from '../lib/checks'
import { Banner, Card, H2, Page, PageHead, Section, StatusPill } from '../ui'

const pending = (what: string) => (
  <span className="text-[#0E1B2C]/50">Not measured yet. {what}</span>
)

export default function Trust() {
  const cases = SAMPLES.map((s) => ({ s, got: overall(runChecks(s)) }))
  const passed = cases.filter((c) => c.got === c.s.expected).length
  return (
    <Page>
      <PageHead
        label="Trust"
        title="How it is tested"
        intro="Here is how the checker is tested, what it limits itself to, and what it still gets wrong."
      />

      <H2>How it was tested</H2>
      <p className="mt-3 text-sm md:text-[15px] text-[#0E1B2C]/70 leading-relaxed max-w-2xl">
        Test cases are written first with known answers, then the code is built to pass them (test-first). The test
        cases include one clean case and others that each hide one planted problem: an expired licence, a
        different address, a near-identical name, a PAN that does not match the GSTIN. Below, the live engine on this
        page is run against those known answers every time you open it.
      </p>
      <Card className="mt-6">
        <p className="text-sm font-medium">{passed} of {cases.length} test cases give the expected result</p>
        <ul className="mt-3 divide-y divide-gray-200 text-sm">
          {cases.map(({ s, got }) => (
            <li key={s.id} className="py-2 flex items-center justify-between gap-3">
              <span>{s.label}</span>
              <span className="flex items-center gap-2 text-[#0E1B2C]/50">expected <StatusPill s={s.expected} /> got <StatusPill s={got} /></span>
            </li>
          ))}
        </ul>
      </Card>

      <Section>
        <H2>Accuracy, cost and speed</H2>
        <div className="mt-6 grid sm:grid-cols-3 gap-3">
          <Card><p className="text-xs uppercase tracking-wider text-[#0E1B2C]/50">Accuracy</p><p className="mt-2 text-sm">{passed} of {cases.length} on the small test set. {pending('Larger test run to come.')}</p></Card>
          <Card><p className="text-xs uppercase tracking-wider text-[#0E1B2C]/50">Cost per case</p><p className="mt-2 text-sm">{pending('Fill in from the model usage logs.')}</p></Card>
          <Card><p className="text-xs uppercase tracking-wider text-[#0E1B2C]/50">Speed</p><p className="mt-2 text-sm">{pending('Fill in from timed end-to-end runs.')}</p></Card>
        </div>
        <p className="mt-3 text-xs text-[#0E1B2C]/50">We show "not measured" rather than a guessed figure. Replace these when the numbers exist.</p>
      </Section>

      <Section>
        <H2>What it gets wrong</H2>
        <ul className="mt-4 space-y-2 text-sm text-[#0E1B2C]/70 list-disc pl-5 max-w-2xl leading-relaxed">
          <li>Spelling variants (Pvt against Private, Shri against Shree) often land in "needs review" instead of passing, so analysts still clear some by hand.</li>
          <li>The similarity thresholds (0.95 and 0.70 for names, 0.90 and 0.60 for addresses) are starting values, not proven for real banks.</li>
          <li>Text is read from PDFs directly and from photos with OCR. OCR can misread blurry or skewed photos, and the reading accuracy has not been measured yet. A GSTIN misread by one character is repaired using its check digit; other misreads are only caught when the documents disagree with each other.</li>
        </ul>
      </Section>

      <Section>
        <H2>Controls and limits</H2>
        <div className="mt-6 grid sm:grid-cols-2 gap-3">
          {[
            ['Only code sets a status', 'The AI cannot mark anything verified or set a risk tier. Each rule is enforced in code and covered by a test.'],
            ['A person decides the risky cases', 'The agent only approves verified and low-risk applications. It never rejects. Medium and high-risk cases need an operator and a written reason.'],
            ['Personal data stays hidden', 'The AI only receives data with personal identifiers already removed.'],
            ['Every finding cites a source', 'Each check names the document it came from, so it can be inspected.'],
            ['Runs are kept', 'A request for more documents starts a new numbered run. Earlier runs never change.'],
            ['One email per decision', 'Each decision sends the applicant exactly one email, kept on record. It never contains internal details.'],
            ['Applicants see only their own', 'An applicant sees their own applications and the decision, never the checks or the risk tier.'],
          ].map(([t, d]) => (
            <Card key={t}><p className="font-medium">{t}</p><p className="mt-2 text-sm text-[#0E1B2C]/70 leading-relaxed">{d}</p></Card>
          ))}
        </div>
      </Section>

      <div className="mt-14"><Banner><strong>Not financial advice.</strong> This tool prepares a case for human review. It is not financial, credit, legal or investment advice.</Banner></div>
    </Page>
  )
}
