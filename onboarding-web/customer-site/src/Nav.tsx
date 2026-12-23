import Logo from './Logo'
import { btn } from './ui'
import type { Route } from './lib/useRoute'
import { signOut, AuthUser } from './lib/auth'
import { NAV_LINKS, BRAND_SUFFIX } from './site'

export default function Nav({ route, user }: { route: Route; user: AuthUser | null }) {
  const dark = route === 'home' // the home page is ink and mint, so the bar over it is too
  const ink = dark ? 'text-[#F4F1EA]' : 'text-[#191919]'
  const soft = dark ? 'text-[#F4F1EA]/70 hover:text-[#F4F1EA]' : 'text-[#191919]/70 hover:text-[#191919]'
  return (
    <nav className={`${dark ? 'bg-[#0E1B2C] ' : ''}fixed top-0 left-0 right-0 z-50 flex items-center justify-between px-6 sm:px-10 md:px-14 py-4 sm:py-5`}>
      <a href="#/home" className="flex items-center gap-2.5 flex-1">
        <Logo className={`w-6 h-6 ${ink}`} />
        <span className={`font-semibold text-base tracking-tight ${ink}`}>
          Onboarding Checker{BRAND_SUFFIX && <span className="font-normal opacity-50"> {BRAND_SUFFIX}</span>}
        </span>
      </a>
      <div className="hidden md:flex items-center gap-8">
        {NAV_LINKS.map(([r, l]) => (
          <a key={r} href={`#/${r}`} className={`text-sm transition-colors duration-200 ${route === r ? ink : soft}`}>{l}</a>
        ))}
      </div>
      <div className="flex-1 flex justify-end items-center gap-4">
        {user ? (
          <>
            <span className={`hidden sm:inline text-sm opacity-50 ${ink}`}>{user.email}</span>
            <button onClick={signOut} className={`text-sm transition-colors duration-200 ${soft}`}>Sign out</button>
          </>
        ) : (
          <a href="#/login" className={`px-5 py-2.5 ${dark ? 'bg-[#3FBF8F] text-[#0E1B2C] text-sm font-medium rounded-lg' : btn}`}>Log in</a>
        )}
      </div>
    </nav>
  )
}
