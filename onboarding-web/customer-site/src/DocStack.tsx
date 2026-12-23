import { ReactNode, useEffect, useLayoutEffect, useRef, useState } from 'react'

// Home page colours ("ink and mint"). The sheets are solid white so that none shows through another.
const sheets = ['Application form', 'PAN card', 'GST certificate', 'Electricity bill', 'Partnership deed', 'Udyam certificate', 'Identity card']
const steps = ['Drop in your documents.', 'We check them against each other.', 'Checked, and ready for a decision.']
const clamp = (n: number) => Math.min(1, Math.max(0, n))

/** The home page's opening scene: loose documents around the headline that gather into one checked stack as the page scrolls. */
export default function DocStack({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLElement>(null)
  const scene = useRef<HTMLDivElement>(null)
  const words = useRef<HTMLDivElement>(null)
  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const [p, setP] = useState(still ? 1 : 0)
  const [size, setSize] = useState({ w: 1280, h: 800, top: 520 })

  useLayoutEffect(() => {
    const measure = () => setSize({ w: scene.current!.clientWidth, h: scene.current!.clientHeight, top: words.current!.offsetTop + words.current!.offsetHeight })
    const watch = new ResizeObserver(measure)
    watch.observe(scene.current!)
    watch.observe(words.current!)
    measure()
    return () => watch.disconnect()
  }, [])

  useEffect(() => {
    if (still) return
    let frame = 0
    const read = () => {
      frame = 0
      const box = ref.current!.getBoundingClientRect()
      setP(clamp(-box.top / (box.height - scene.current!.clientHeight)))
    }
    const onScroll = () => { frame ||= requestAnimationFrame(read) }
    read()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll)
    return () => { cancelAnimationFrame(frame); window.removeEventListener('scroll', onScroll); window.removeEventListener('resize', onScroll) }
  }, [still])

  const { w, h, top } = size
  const gather = clamp((p - 0.1) / 0.6)
  const spread = 1 - gather
  const drop = clamp(gather * 2) // sheets move down first, then in, so they never cross the words
  const tick = clamp((p - 0.72) / 0.15)

  // Every sheet keeps clear of the words: below them, and on wide screens also out to the sides.
  const wide = w >= 1280
  const sh = Math.max(110, Math.min(230, h - top - 60))
  const sw = sh * 0.75
  const low = top + (h - top) / 2
  const side = w / 2 - 120
  const from: [number, number, number][] = wide
    ? [[-side, h * 0.3, -14], [-side + 30, h * 0.66, 11], [-sw * 1.5, low + 8, -7], [sw * 1.5, low + 8, 8], [side - 30, h * 0.66, -11], [side, h * 0.3, 15], [0, low, 3]]
    : [-1, -0.5, 0.5, 1, 0].map((k, i) => [k * (w / 2 - sw / 2 - 6), low + (i % 2 ? 14 : -10), k * 14])
  const count = from.length

  return (
    <section ref={ref} className={`relative bg-[#0E1B2C] ${still ? '' : 'h-[260vh]'}`}>
      <div ref={scene} className="sticky top-0 h-screen min-h-[700px] overflow-hidden">
        <div ref={words} className="relative z-20 flex flex-col items-center text-center pt-24 md:pt-28 px-4">
          {children}
          <p className="mt-5 text-sm font-medium text-[#3FBF8F]">{steps[p < 0.3 ? 0 : p < 0.72 ? 1 : 2]}</p>
        </div>
        <div aria-hidden="true" className="absolute inset-0" style={{ perspective: '1100px' }}>
          {from.map(([x, y, turn], i) => {
            const last = i === count - 1
            const step = (count - 1 - i) * 6 // the finished stack shows its edges
            return (
              <div
                key={sheets[i]}
                className="absolute left-1/2 top-0 bg-[#F7F4EC] rounded border border-black/10 shadow-xl p-3 text-left text-[#0E1B2C]"
                style={{
                  width: sw, height: sh, marginLeft: -sw / 2, marginTop: -sh / 2, zIndex: i,
                  transform: `translate3d(${x * spread + step * gather}px, ${y * (1 - drop) + (low - step * gather) * drop}px, 0) rotateX(${18 * spread}deg) rotateY(${(-x / Math.max(w, 1)) * 40 * spread}deg) rotate(${turn * spread}deg)`,
                }}
              >
                <p className="text-[11px] sm:text-xs font-medium">{sheets[i]}</p>
                {[85, 65, 90, 50, 75].map((width, row) => <div key={row} className="mt-[9%] h-1 bg-[#D9D6CD]" style={{ width: `${width}%` }} />)}
                {last && (
                  <div className="absolute inset-0 flex items-center justify-center" style={{ opacity: tick, transform: `scale(${0.6 + 0.4 * tick})` }}>
                    <svg viewBox="0 0 24 24" className="w-1/2 aspect-square rounded-full bg-[#3FBF8F] p-[10%]" fill="none" stroke="#0E1B2C" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"><path d="M4 12.5l5 5L20 6.5" /></svg>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </div>
    </section>
  )
}
