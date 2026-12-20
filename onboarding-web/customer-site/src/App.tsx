import Nav from './Nav'
import { useAuth } from './lib/auth'
import { useRoute } from './lib/useRoute'
import Home from './pages/Home'
import How from './pages/How'
import Trust from './pages/Trust'
import About from './pages/About'
import Login from './pages/Login'
import Intake from './pages/Intake'
import Status from './pages/Status'

export default function App() {
  const route = useRoute()
  const user = useAuth()
  return (
    <div className="min-h-screen bg-white overflow-x-hidden">
      <Nav route={route} user={user} />
      {route === 'home' && <Home />}
      {route === 'how' && <How />}
      {route === 'intake' && <Intake user={user} />}
      {route === 'status' && <Status user={user} />}
      {route === 'trust' && <Trust />}
      {route === 'about' && <About />}
      {route === 'login' && <Login user={user} />}
      {route !== 'home' && route !== 'login' && (
        <footer className="max-w-5xl mx-auto px-6 sm:px-10 pb-10 text-xs text-[#191919]/40">
          Research prototype. All data is synthetic, so do not upload real documents. Not financial advice.
        </footer>
      )}
    </div>
  )
}
