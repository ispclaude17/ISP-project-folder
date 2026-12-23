import { ArrowRight } from 'lucide-react'
import DocStack from '../DocStack'
import { Label } from '../ui'

const rows: [string, string, string][] = [
  ['01', 'How it works', 'how'],
  ['02', 'Apply', 'intake'],
  ['03', 'Trust', 'trust'],
]

export default function Home() {
  return (
    <div className="bg-[#0E1B2C]">
      <DocStack>
        <h1 className="font-serif leading-[1.1] tracking-tighter text-[#F4F1EA] font-normal text-[clamp(2.25rem,min(8vw,9vh),5.5rem)]">
          Open your business
          <br />
          account, no wait.
        </h1>
        <p className="max-w-sm sm:max-w-md mt-4 md:mt-6 text-sm md:text-base text-[#F4F1EA]/70 leading-relaxed">
          Upload your documents step by step, see where your application stands, and get a clear letter at the end. A person at the bank always makes the decision.
        </p>
        <a href="#/intake" className="mt-5 md:mt-7 px-6 sm:px-8 py-3 rounded-lg bg-[#3FBF8F] text-[#0E1B2C] text-sm font-medium hover:bg-[#5ACDA2] transition-colors duration-200">Start your application</a>
      </DocStack>

      <div className="mx-auto w-full max-w-5xl px-4 sm:px-6 py-12">
        <div className="bg-[#F7F4EC] rounded-xl px-5 sm:px-8 md:px-12 py-8 sm:py-12">
          <div className="grid md:grid-cols-2 gap-6 sm:gap-8 md:gap-16">
            <div>
              <Label>What happens next?</Label>
              <h2 className="mt-3 text-2xl sm:text-3xl md:text-4xl font-serif font-normal leading-tight tracking-tight">
                You upload, we check,
                <br className="hidden sm:block" /> a person decides
              </h2>
            </div>
            <div className="flex items-end">
              <p className="text-sm md:text-[15px] text-[#191919]/70 leading-relaxed">
                Your documents are checked against each other for mismatches. A bank analyst reviews anything unusual, and you get a plain-language letter with the outcome.
              </p>
            </div>
          </div>
          <div className="mt-6 sm:mt-8 md:mt-10 h-px bg-[#D9D6CD] w-full" />
          <div className="grid sm:grid-cols-3 gap-2 sm:gap-3 pt-4 sm:pt-6">
            {rows.map(([n, label, r]) => (
              <a
                key={n}
                href={`#/${r}`}
                className="group flex items-center justify-between bg-[#ECE8DD] hover:bg-[#E2DDCF] transition-all duration-200 cursor-pointer px-4 sm:px-6 py-3.5 sm:py-4 text-sm"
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
    </div>
  )
}
