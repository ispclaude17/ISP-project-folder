import Nav from './Nav'
import { useAuth } from './lib/auth'
import { useRoute } from './lib/useRoute'
import Home from './pages/Home'
import How from './pages/How'
import Try from './pages/Try'
import Trust from './pages/Trust'
import About from './pages/About'
import Login from './pages/Login'

export default function App() {
  const route = useRoute()
  const user = useAuth()
  return (
    <div className="min-h-screen bg-white overflow-x-hidden">
      <Nav route={route} user={user} />
      {route === 'home' && <Home />}
      {route === 'how' && <How />}
      {route === 'try' && <Try key="queue" user={user} />}
      {route === 'rules' && <Try key="rules" user={user} startOn="rules" />}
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
