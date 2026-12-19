import { useEffect, useRef } from 'react'
import QRCode from 'qrcode'
import { Card, H2, Page, PageHead } from '../ui'

const TEAM = 'Group 1 ISP'
const MEMBERS = ['Khush Rajde', 'Josh Sheth', 'Yash Brahmbhatt', 'Rohan Khambhatta']
const REPO = 'https://github.com/ispclaude17/ISP-project-folder.git'
const SLIDES = '#'
const EMAIL = 'team@example.com'

export default function About() {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    if (ref.current) QRCode.toCanvas(ref.current, window.location.origin + window.location.pathname, { width: 176, margin: 1, color: { dark: '#191919', light: '#ffffff' } })
  }, [])
  const link = 'underline hover:text-[#191919] text-[#191919]/80'
  return (
    <Page>
      <PageHead label="About" title="Who built this" intro="A small team exploring how AI agents can prepare, not replace, human work in bank onboarding." />
      <div className="grid md:grid-cols-3 gap-3">
        <Card className="md:col-span-2 grid gap-5 text-sm">
          <div><p className="text-[#191919]/50 text-xs uppercase tracking-wider">Built by</p><p className="mt-1 font-medium">{TEAM}</p><ul className="mt-1 text-[#191919]/80">{MEMBERS.map((m) => <li key={m}>{m}</li>)}</ul></div>
          <div><p className="text-[#191919]/50 text-xs uppercase tracking-wider">Code</p><a className={`mt-1 block ${link}`} href={REPO}>{REPO}</a></div>
          <div><p className="text-[#191919]/50 text-xs uppercase tracking-wider">Slides and poster</p><a className={`mt-1 block ${link}`} href={SLIDES}>Open the slides (link to be added)</a></div>
          <div><p className="text-[#191919]/50 text-xs uppercase tracking-wider">Contact</p><a className={`mt-1 block ${link}`} href={`mailto:${EMAIL}`}>{EMAIL}</a></div>
        </Card>
        <Card className="flex flex-col items-center text-center">
          <canvas ref={ref} width={176} height={176} />
          <p className="mt-3 text-sm text-[#191919]/70">Scan to open this site</p>
          <p className="mt-1 text-xs text-[#191919]/40">Points to the address this page is served from. Re-check after you deploy.</p>
        </Card>
      </div>
      <div className="mt-12"><H2>Why we built it</H2>
        <p className="mt-3 text-sm md:text-[15px] text-[#191919]/70 leading-relaxed max-w-2xl">Market research showed banks lose clients to slow onboarding. The best fit was preparing the case for a human analyst, with every finding backed by evidence a person can see.</p>
      </div>
    </Page>
  )
}
