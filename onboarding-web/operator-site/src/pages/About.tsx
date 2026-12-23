import { useEffect, useRef } from 'react'
import QRCode from 'qrcode'
import { Card, H2, Page, PageHead } from '../ui'

const TEAM = 'Group 1 ISP'
const MEMBERS = ['Khush Rajde', 'Josh Sheth', 'Yash Brahmbhatt', 'Rohan Khambhatta']
const REPO = 'https://github.com/ispclaude17/ISP-project-folder.git'

export default function About() {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    if (ref.current) QRCode.toCanvas(ref.current, window.location.origin + window.location.pathname, { width: 176, margin: 1, color: { dark: '#0E1B2C', light: '#ffffff' } })
  }, [])
  const link = 'underline hover:text-[#0E1B2C] text-[#0E1B2C]/80'
  return (
    <Page>
      <PageHead label="About" title="Who built this" intro="A small team building an AI agent that checks small-business account applications, decides the clear cases and hands the risky ones to a person." />
      <div className="grid md:grid-cols-3 gap-3">
        <Card className="md:col-span-2 grid gap-5 text-sm">
          <div><p className="text-[#0E1B2C]/50 text-xs uppercase tracking-wider">Built by</p><p className="mt-1 font-medium">{TEAM}</p><ul className="mt-1 text-[#0E1B2C]/80">{MEMBERS.map((m) => <li key={m}>{m}</li>)}</ul></div>
          <div><p className="text-[#0E1B2C]/50 text-xs uppercase tracking-wider">Code</p><a className={`mt-1 block ${link}`} href={REPO}>{REPO}</a></div>
        </Card>
        <Card className="flex flex-col items-center text-center">
          <canvas ref={ref} width={176} height={176} />
          <p className="mt-3 text-sm text-[#0E1B2C]/70">Scan to open this site</p>
          <p className="mt-1 text-xs text-[#0E1B2C]/40">Opens the address this page is served from.</p>
        </Card>
      </div>
      <div className="mt-12"><H2>Why we built it</H2>
        <p className="mt-3 text-sm md:text-[15px] text-[#0E1B2C]/70 leading-relaxed max-w-2xl">Market research showed banks lose clients to slow onboarding. The best fit was an agent that does the repetitive comparing, approves what is clearly fine, and brings everything else to a human analyst with every finding backed by evidence a person can see.</p>
      </div>
    </Page>
  )
}
