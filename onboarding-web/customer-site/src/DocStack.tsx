import { useEffect, useRef, useState } from 'react'
import { Label } from './ui'

const sheets = ['Application form', 'PAN card', 'GST certificate', 'Electricity bill', 'Partnership deed']
const steps = ['You drop in your documents', 'We check them against each other', 'Checked, and ready for a decision']
const clamp = (n: number) => Math.min(1, Math.max(0, n))

/** Loose documents in 3D that gather into one checked stack as the page scrolls. */
export default function DocStack() {
  const ref = useRef<HTMLElement>(null)
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const [p, setP] = useState(still ? 1 : 0)

  useEffect(() => {
    if (still) return
    let frame = 0
    const read = () => {
      frame = 0
      const box = ref.current!.getBoundingClientRect()
      setP(clamp(-box.top / (box.height - window.innerHeight)))
    }
    const onScroll = () => { frame ||= requestAnimationFrame(read) }
    read()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll)
    return () => { cancelAnimationFrame(frame); window.removeEventListener('scroll', onScroll); window.removeEventListener('resize', onScroll) }
  }, [still])

  const spread = 1 - clamp((p - 0.15) / 0.55)
  const tick = clamp((p - 0.7) / 0.15)

  return (
    <section ref={ref} className={`relative bg-[#F4F3F3] ${still ? '' : 'h-[300vh]'}`}>
      <div className="sticky top-0 h-screen min-h-[560px] flex flex-col items-center justify-center overflow-hidden px-4 text-center">
        <Label>How your application comes together</Label>
        <h2 className="mt-3 font-serif text-2xl sm:text-4xl tracking-tight leading-tight">{steps[p < 0.3 ? 0 : p < 0.75 ? 1 : 2]}</h2>
        <div aria-hidden="true" className="relative mt-10 w-full h-[320px] sm:h-[380px]" style={{ perspective: '1100px' }}>
          <div className="absolute inset-0" style={{ transformStyle: 'preserve-3d', transform: `rotateX(${8 * spread + 6}deg)` }}>
            {sheets.map((name, i) => {
              const side = i - 2
              return (
                <div
                  key={name}
                  className="absolute left-1/2 top-1/2 w-[150px] h-[200px] sm:w-[200px] sm:h-[270px] -ml-[75px] -mt-[100px] sm:-ml-[100px] sm:-mt-[135px] bg-white border border-gray-200 shadow-md p-3 sm:p-4 text-left"
                  style={{
                    transform: `translate3d(calc(${side * spread} * min(17vw, 210px) + ${(4 - i) * 7 * (1 - spread)}px), ${Math.sin(i * 2.1) * 36 * spread - (4 - i) * 7 * (1 - spread)}px, ${-Math.abs(side) * 90 * spread + i * 18}px) rotateY(${-side * 22 * spread}deg) rotateZ(${side * 4 * spread}deg)`,
                  }}
                >
                  <p className="text-[11px] sm:text-xs font-medium">{name}</p>
                  {[85, 70, 90, 55, 80, 40].map((w, row) => <div key={row} className="mt-3 sm:mt-5 h-1 bg-gray-200" style={{ width: `${w}%` }} />)}
                  {i === sheets.length - 1 && (
                    <div className="absolute inset-0 flex items-center justify-center" style={{ opacity: tick, transform: `scale(${0.6 + 0.4 * tick})` }}>
                      <svg viewBox="0 0 24 24" className="w-20 h-20 sm:w-24 sm:h-24 rounded-full bg-emerald-700 p-4" fill="none" stroke="white" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><path d="M4 12.5l5 5L20 6.5" /></svg>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </div>
        <a href="#/intake" className="mt-8 text-sm underline" style={{ opacity: tick, pointerEvents: tick > 0.5 ? 'auto' : 'none' }}>Start your application</a>
      </div>
    </section>
  )
}
