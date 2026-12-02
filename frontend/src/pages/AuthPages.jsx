import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { useToast } from '../components/Toasts'
import { Alert, Button, Card, Field } from '../components/ui'

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function safeNext(value) {
  // Only same-app paths: never redirect to another site after login.
  if (!value || !value.startsWith('/') || value.startsWith('//')) return '/app'
  if (value.startsWith('/login') || value.startsWith('/register')) return '/app'
  return value
}

function AuthCard({ title, subtitle, children, footer }) {
  return (
    <div className="mx-auto flex max-w-md flex-col gap-6 pt-4 md:pt-10">
      <div className="text-center">
        <h1 className="text-2xl font-semibold tracking-tight md:text-3xl">{title}</h1>
        <p className="mt-2 text-sm text-muted">{subtitle}</p>
      </div>
      <Card className="p-6 shadow-modal md:p-8">{children}</Card>
      <p className="text-center text-sm text-muted">{footer}</p>
    </div>
  )
}

export function LoginPage() {
  const { login, expired, clearExpired } = useAuth()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const { notify } = useToast()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)

  const submit = async (event) => {
    event.preventDefault()
    setError(null)
    if (!EMAIL_PATTERN.test(email.trim())) return setError('Enter a valid email address.')
    if (!password) return setError('Enter your password.')
    setLoading(true)
    try {
      const me = await login(email, password)
      clearExpired()
      notify(`Welcome back, ${me.email}.`, 'success')
      navigate(safeNext(params.get('next')), { replace: true })
    } catch (err) {
      setError(err.status === 401 ? 'Invalid email or password.' : err.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthCard
      title="Welcome back"
      subtitle="Sign in to upload a recording and follow its progress."
      footer={
        <>
          New here?{' '}
          <Link to="/register" className="text-violet transition hover:text-cyan">
            Create an account
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        <AnimatePresence>
          {expired && <Alert tone="warning">Your session expired. Please sign in again.</Alert>}
          {error && <Alert>{error}</Alert>}
        </AnimatePresence>
        <Field label="Email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" autoFocus />
        <Field label="Password" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Your password" />
        <Button type="submit" loading={loading} className="mt-2 w-full py-3">
          Sign in
        </Button>
      </form>
    </AuthCard>
  )
}

function passwordStrength(password) {
  let score = 0
  if (password.length >= 12) score += 1
  if (password.length >= 16) score += 1
  if (/[A-Z]/.test(password) && /[a-z]/.test(password)) score += 1
  if (/\d/.test(password) || /[^A-Za-z0-9]/.test(password)) score += 1
  return score
}

export function RegisterPage() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const { notify } = useToast()
  const [form, setForm] = useState({ fullName: '', email: '', password: '', confirm: '' })
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [loading, setLoading] = useState(false)

  const set = (field) => (event) => {
    setForm((current) => ({ ...current, [field]: event.target.value }))
    // An error disappears as soon as the user edits that field.
    setErrors((current) => (current[field] ? { ...current, [field]: undefined } : current))
  }

  const validate = () => {
    const next = {}
    if (form.fullName.trim().length > 120) next.fullName = 'Use at most 120 characters.'
    if (!EMAIL_PATTERN.test(form.email.trim())) next.email = 'Enter a valid email address.'
    if (form.password.length < 12) next.password = 'Use at least 12 characters.'
    else if (form.password.length > 128) next.password = 'Use at most 128 characters.'
    if (form.confirm !== form.password) next.confirm = 'The passwords do not match.'
    setErrors(next)
    return Object.keys(next).length === 0
  }

  const submit = async (event) => {
    event.preventDefault()
    setFormError(null)
    if (!validate()) return
    setLoading(true)
    try {
      await register(form.email, form.password, form.fullName)
      notify('Your account is ready.', 'success')
      navigate('/app', { replace: true })
    } catch (err) {
      if (err.status === 409) setErrors({ email: 'An account with this email already exists.' })
      else if (err.fields && Object.keys(err.fields).length) {
        setErrors({ email: err.fields.email, password: err.fields.password, fullName: err.fields.full_name })
      } else setFormError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const strength = passwordStrength(form.password)
  const strengthLabel = ['Too short', 'Fair', 'Good', 'Strong', 'Very strong'][strength]
  const strengthColor = ['#f87171', '#fbbf24', '#38bdf8', '#6366f1', '#34d399'][strength]

  return (
    <AuthCard
      title="Create your account"
      subtitle="Your documents are emailed to the address you register with."
      footer={
        <>
          Already registered?{' '}
          <Link to="/login" className="text-violet transition hover:text-cyan">
            Sign in
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        <AnimatePresence>{formError && <Alert>{formError}</Alert>}</AnimatePresence>
        <Field label="Full name (optional)" autoComplete="name" value={form.fullName} onChange={set('fullName')} error={errors.fullName} placeholder="Used to greet you in the email" />
        <Field label="Email" type="email" autoComplete="email" value={form.email} onChange={set('email')} error={errors.email} placeholder="you@example.com" />
        <div className="flex flex-col gap-2">
          <Field label="Password" type="password" autoComplete="new-password" value={form.password} onChange={set('password')} error={errors.password} hint="At least 12 characters." />
          {form.password && (
            <div className="flex items-center gap-3">
              <div className="h-1 flex-1 overflow-hidden rounded-full bg-raised">
                <motion.div className="h-full rounded-full" animate={{ width: `${Math.max(1, strength) * 25}%`, backgroundColor: strengthColor }} transition={{ duration: 0.3 }} />
              </div>
              <span className="font-mono text-[11px] text-muted">{strengthLabel}</span>
            </div>
          )}
        </div>
        <Field label="Confirm password" type="password" autoComplete="new-password" value={form.confirm} onChange={set('confirm')} error={errors.confirm} />
        <Button type="submit" loading={loading} className="mt-2 w-full py-3">
          Create account
        </Button>
      </form>
    </AuthCard>
  )
}
