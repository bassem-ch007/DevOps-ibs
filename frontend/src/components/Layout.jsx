import { AnimatePresence, motion, useIsPresent } from 'motion/react'
import { Link, Navigate, NavLink, useLocation, useNavigate, useOutlet } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { Button, Logo, Spinner } from './ui'
import { useToast } from './Toasts'

export function AppShell() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const { notify } = useToast()
  const location = useLocation()
  const outlet = useOutlet()

  const onLogout = async () => {
    await logout()
    notify('You are signed out.', 'info')
    navigate('/', { replace: true })
  }

  return (
    <div className="canvas-bg flex min-h-dvh flex-col">
      <header className="glass sticky top-0 z-40 border-b border-line-strong/50">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 md:px-6">
          <Link to={user ? '/app' : '/'} aria-label="Home">
            <Logo />
          </Link>
          {user ? (
            <nav className="flex items-center gap-1 sm:gap-3">
              <NavLink
                to="/app"
                end
                className={({ isActive }) =>
                  `hidden rounded-control px-3 py-2 text-sm transition sm:block ${isActive ? 'bg-raised text-signal' : 'text-muted hover:text-signal'}`
                }
              >
                New recording
              </NavLink>
              <span className="hidden max-w-56 truncate rounded-full border border-line bg-shelf px-3 py-1 font-mono text-xs text-violet md:block" title={user.email}>
                {user.email}
              </span>
              <Button variant="ghost" onClick={onLogout} className="px-3">
                Sign out
              </Button>
            </nav>
          ) : (
            <nav className="flex items-center gap-2">
              <Link to="/login" className="rounded-control px-3 py-2 text-sm text-muted transition hover:text-signal">
                Sign in
              </Link>
              <Link
                to="/register"
                className="rounded-control bg-indigo px-4 py-2 text-sm font-semibold text-signal transition hover:bg-indigo-hover hover:shadow-glow-strong"
              >
                Create account
              </Link>
            </nav>
          )}
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 md:px-6 md:py-12">
        {/* Only the page area animates between routes; the header stays mounted. */}
        <AnimatePresence mode="wait" initial={false}>
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
          >
            {outlet}
          </motion.div>
        </AnimatePresence>
      </main>
      <footer className="border-t border-line py-6 text-center font-mono text-[11px] tracking-wider text-placeholder uppercase">
        English audio · mp3 · wav · m4a · flac · up to 24 MB
      </footer>
    </div>
  )
}

export function FullPageLoader() {
  return (
    <div className="grid min-h-dvh place-items-center bg-canvas">
      <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="flex flex-col items-center gap-4 text-muted">
        <Logo />
        <Spinner className="text-indigo" />
      </motion.div>
    </div>
  )
}

/** Only for signed-in users; otherwise to /login?next=... */
export function RequireAuth({ children }) {
  const { status, signedOut } = useAuth()
  const location = useLocation()
  // A page animating out re-renders with the NEW location: it must never redirect again.
  const isPresent = useIsPresent()
  if (status === 'loading') return <FullPageLoader />
  if (status !== 'authenticated') {
    if (!isPresent) return null
    if (signedOut) return <Navigate to="/" replace />
    const target = location.pathname + location.search
    const isAuthPage = location.pathname === '/login' || location.pathname === '/register'
    const next = isAuthPage ? '' : `?next=${encodeURIComponent(target)}`
    return <Navigate to={`/login${next}`} replace />
  }
  return children
}

/** Sign-in / sign-up pages: signed-in users go straight to the app. */
export function GuestOnly({ children }) {
  const { status } = useAuth()
  const isPresent = useIsPresent()
  if (status === 'loading') return <FullPageLoader />
  if (status === 'authenticated') return isPresent ? <Navigate to="/app" replace /> : null
  return children
}
