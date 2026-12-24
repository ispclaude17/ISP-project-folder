import { btn, Card, H2, Label, Page, PageHead, Section } from '../ui'

const PLANS = [
  { name: 'Starter', price: '₹6,999', per: 'a month', covers: '200 applications a month included, then ₹30 each.', fit: 'For a single branch or a small lender.' },
  { name: 'Growth', price: '₹19,999', per: 'a month', covers: '1,000 applications a month included, then ₹18 each.', fit: 'For a bank or lender onboarding across branches.' },
  { name: 'Enterprise', price: 'Custom', per: 'quote', covers: 'Volume, hosting and terms agreed with you.', fit: 'For large banks with their own systems and policies.' },
]

const INCLUDED = [
  ['Applicant website', 'Businesses upload all their documents at once and follow their status.'],
  ['Operator workspace', 'Your analysts review flagged cases with the evidence and source document.'],
  ['Checks and risk tiers', 'Format, name, address, expiry and register checks, each with a citation.'],
  ['Letters to applicants', 'Approval, rejection and more-documents letters in plain language.'],
  ['Rules your team approves', 'The system suggests matching rules; nothing applies until a person approves it.'],
  ['All five business types', 'Proprietorships, partnerships, LLPs, private limited and one person companies.'],
]

export default function Pricing() {
  return (
    <Page>
      <PageHead label="Pricing" title="What it costs" intro="Sold to banks and lenders as a monthly subscription. Businesses applying for an account pay nothing." />
      <div className="grid md:grid-cols-3 gap-3">
        {PLANS.map((p) => (
          <Card key={p.name} className="flex flex-col">
            <Label>{p.name}</Label>
            <p className="mt-3"><span className="font-serif text-4xl tracking-tight">{p.price}</span> <span className="text-sm opacity-60">{p.per}</span></p>
            <p className="mt-4 text-sm leading-relaxed">{p.covers}</p>
            <p className="mt-2 text-sm opacity-60 leading-relaxed">{p.fit}</p>
          </Card>
        ))}
      </div>
      <p className="mt-4 text-xs opacity-50">Prices exclude GST. Official PAN and GSTIN verification fees, email sending and a custom domain are not included.</p>
      <Section>
        <H2>In every plan</H2>
        <div className="mt-5 grid sm:grid-cols-2 gap-3">
          {INCLUDED.map(([t, d]) => (
            <Card key={t}><p className="font-medium text-sm">{t}</p><p className="mt-2 text-sm opacity-70 leading-relaxed">{d}</p></Card>
          ))}
        </div>
      </Section>
      <Section>
        <H2>Interested?</H2>
        <p className="mt-3 text-sm opacity-70 leading-relaxed max-w-xl">Speak to the team that built it about a plan for your bank.</p>
        <a href="#/about" className={`inline-block mt-5 px-6 py-3 ${btn}`}>Meet the team</a>
      </Section>
    </Page>
  )
}
