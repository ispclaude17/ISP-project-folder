import { ReactNode } from 'react'
import type { Status } from './lib/checks'

export const btn =
  'bg-[#3FBF8F] text-[#0E1B2C] text-sm font-medium rounded-lg hover:bg-[#5ACDA2] transition-colors duration-200 disabled:opacity-40 disabled:cursor-not-allowed'

export const Label = ({ children }: { children: ReactNode }) => (
  <p className="text-[11px] uppercase tracking-[0.2em] opacity-50 font-medium">{children}</p>
)

export function PageHead({ label, title, intro }: { label: string; title: ReactNode; intro: string }) {
  return (
    <header className="pt-28 sm:pt-32 pb-10 max-w-3xl">
      <Label>{label}</Label>
      <h1 className="mt-3 font-serif text-4xl sm:text-5xl md:text-6xl leading-[1.1] tracking-tighter">{title}</h1>
      <p className="mt-5 text-sm md:text-base opacity-70 leading-relaxed max-w-xl">{intro}</p>
    </header>
  )
}

export const Page = ({ children }: { children: ReactNode }) => (
  <main className="max-w-5xl mx-auto px-6 sm:px-10 pb-24 text-[#F4F1EA]">{children}</main>
)

export const H2 = ({ children }: { children: ReactNode }) => (
  <h2 className="font-serif text-2xl sm:text-3xl tracking-tight leading-tight">{children}</h2>
)

export const Card = ({ children, className = '' }: { children: ReactNode; className?: string }) => (
  <div className={`bg-[#F7F4EC] text-[#0E1B2C] rounded-xl shadow-sm p-5 sm:p-6 ${className}`}>{children}</div>
)

export const Section = ({ children }: { children: ReactNode }) => (
  <section className="mt-14 pt-10 border-t border-white/15">{children}</section>
)

export const Banner = ({ children }: { children: ReactNode }) => (
  <div className="bg-[#ECE8DD] text-[#0E1B2C] rounded-lg px-4 py-3 text-sm opacity-80 leading-relaxed">{children}</div>
)

const pill: Record<Status, string> = {
  verified: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  review: 'bg-amber-50 text-amber-800 border-amber-200',
  failed: 'bg-red-50 text-red-800 border-red-200',
}
export const StatusPill = ({ s }: { s: Status }) => (
  <span className={`inline-block text-[11px] uppercase tracking-wider font-medium border px-2 py-0.5 ${pill[s]}`}>
    {s === 'review' ? 'needs review' : s}
  </span>
)
