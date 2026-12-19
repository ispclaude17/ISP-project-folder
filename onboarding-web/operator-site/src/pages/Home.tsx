import { ArrowRight } from 'lucide-react'
import BoomerangVideoBg from '../BoomerangVideoBg'
import { btn, Label } from '../ui'

const rows: [string, string, string][] = [
  ['01', 'How it works', 'how'],
  ['02', 'Workspace', 'try'],
  ['03', 'Trust', 'trust'],
]

export default function Home() {
  return (
    <section className="relative flex flex-col items-center overflow-hidden h-screen">
      <BoomerangVideoBg />
      <div className="relative z-10 flex flex-col items-center text-center pt-24 sm:pt-26 md:pt-32 px-4 sm:px-6">
        <h1 className="font-serif text-4xl sm:text-5xl md:text-7xl lg:text-8xl leading-[1.1] tracking-tighter text-[#191919] font-normal">
          Review the case,
          <br />
          not the paperwork.
        </h1>
        <p className="max-w-sm sm:max-w-md mt-5 sm:mt-6 md:mt-8 text-sm md:text-base text-[#191919]/70 leading-relaxed">
          Every flag comes with its evidence and its source document. You acknowledge each one, then approve, ask for more documents or reject.
        </p>
        <a href="#/try" className={`mt-6 sm:mt-8 md:mt-10 px-6 sm:px-8 py-3 sm:py-3.5 ${btn}`}>Open the workspace</a>
      </div>

      <div className="relative z-10 mt-auto w-full max-w-5xl px-4 sm:px-6">
        <div className="bg-white/90 backdrop-blur-sm border border-gray-200 border-b-0 pt-8 sm:pt-12 md:pt-16 px-5 sm:px-8 md:px-12 pb-0 shadow-sm">
          <div className="grid md:grid-cols-2 gap-6 sm:gap-8 md:gap-16">
            <div>
              <Label>What does it do?</Label>
              <h2 className="mt-3 text-2xl sm:text-3xl md:text-4xl font-serif font-normal leading-tight tracking-tight">
                Prepares the case,
                <br className="hidden sm:block" /> the analyst decides
              </h2>
            </div>
            <div className="flex items-end">
              <p className="text-sm md:text-[15px] text-[#191919]/70 leading-relaxed">
                Code does the checking and sets every status. The AI only reads messy text and writes plain-language
                summaries. It never marks anything verified and never makes the decision.
              </p>
            </div>
          </div>
          <div className="mt-6 sm:mt-8 md:mt-10 h-px bg-gray-200 w-full" />
          <div className="grid sm:grid-cols-3 gap-2 sm:gap-3 pt-4 sm:pt-6">
            {rows.map(([n, label, r]) => (
              <a
                key={n}
                href={`#/${r}`}
                className="group flex items-center justify-between bg-[#F4F3F3] hover:bg-[#eaeaea] transition-all duration-200 cursor-pointer px-4 sm:px-6 py-3.5 sm:py-4 text-sm"
              >
                <span>
                  <span className="text-[#191919]/40">{n}</span>
                  <span className="mx-2 text-[#191919]/30">/</span>
                  <span className="font-medium">{label}</span>
                </span>
                <ArrowRight className="w-4 h-4 text-gray-400 group-hover:text-gray-700 group-hover:translate-x-0.5 transition-all duration-200" />
              </a>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}
