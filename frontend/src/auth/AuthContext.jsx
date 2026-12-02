import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { authApi, onUnauthorized } from '../api/client'

const AuthContext = createContext(null)

/**
 * Session state. The JWT stays in the HttpOnly cookie; the app only knows the user
 * returned by GET /auth/me. status: 'loading' | 'authenticated' | 'anonymous'.
 */
export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [status, setStatus] = useState('loading')
  const [expired, setExpired] = useState(false)
  // True after an explicit sign-out: guarded pages then go to the start page, not to /login.
  const [signedOut, setSignedOut] = useState(false)

  useEffect(() => {
    let active = true
    authApi
      .me()
      .then((me) => {
        if (!active) return
        setUser(me)
        setStatus('authenticated')
      })
      .catch(() => {
        if (!active) return
        setUser(null)
        setStatus('anonymous')
      })
    return () => {
      active = false
    }
  }, [])

  // Any 401 from a protected call: the session expired or was revoked elsewhere.
  useEffect(() => {
    onUnauthorized(() => {
      setUser((current) => {
        if (current) setExpired(true)
        return null
      })
      setStatus('anonymous')
    })
    return () => onUnauthorized(null)
  }, [])

  const login = useCallback(async (email, password) => {
    const me = await authApi.login(email.trim(), password)
    setUser(me)
    setStatus('authenticated')
    setExpired(false)
    setSignedOut(false)
    return me
  }, [])

  const register = useCallback(
    async (email, password, fullName) => {
      await authApi.register(email.trim(), password, fullName?.trim() || undefined)
      // Registration does not open a session: log in right after.
      return login(email, password)
    },
    [login],
  )

  const logout = useCallback(async () => {
    try {
      await authApi.logout()
    } finally {
      setSignedOut(true)
      setUser(null)
      setStatus('anonymous')
      setExpired(false)
    }
  }, [])

  const value = useMemo(
    () => ({ user, status, expired, signedOut, login, register, logout, clearExpired: () => setExpired(false) }),
    [user, status, expired, signedOut, login, register, logout],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider')
  return context
}
