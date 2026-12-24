import Nav from './Nav'
import { useAuth } from './lib/auth'
import { useRoute } from './lib/useRoute'
import Home from './pages/Home'
import How from './pages/How'
import Trust from './pages/Trust'
import About from './pages/About'
import Pricing from './pages/Pricing'
import Login from './pages/Login'
import Intake from './pages/Intake'
import Status from './pages/Status'

export default function App() {
  const route = useRoute()
  const user = useAuth()
  return (
    <div className="min-h-screen bg-[#0E1B2C] overflow-x-clip">
      <Nav route={route} user={user} />
      {route === 'home' && <Home />}
      {route === 'how' && <How />}
      {route === 'intake' && <Intake user={user} />}
      {route === 'status' && <Status user={user} />}
      {route === 'trust' && <Trust />}
      {route === 'pricing' && <Pricing />}
      {route === 'about' && <About />}
      {route === 'login' && <Login user={user} />}
      {route !== 'home' && route !== 'login' && (
        <footer className="max-w-5xl mx-auto px-6 sm:px-10 pb-10 text-xs text-[#F4F1EA]/40">
          Not financial advice. <a className="underline" href="/privacy.html">Privacy policy</a>
        </footer>
      )}
    </div>
  )
}
