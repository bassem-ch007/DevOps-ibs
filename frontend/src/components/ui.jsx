import { motion } from 'motion/react'
import { useId } from 'react'

const cx = (...classes) => classes.filter(Boolean).join(' ')

export function Button({ variant = 'primary', loading = false, className, children, disabled, ...props }) {
  const styles = {
    primary:
      'bg-indigo text-signal font-semibold hover:bg-indigo-hover hover:shadow-glow-strong disabled:hover:bg-indigo disabled:hover:shadow-none',
    secondary: 'bg-card text-body border border-line-strong hover:bg-raised hover:text-signal',
    ghost: 'bg-transparent text-muted hover:bg-raised hover:text-cyan',
    danger: 'bg-red-500/10 text-danger border border-red-500/30 hover:bg-danger-strong hover:text-white',
  }
  return (
    <motion.button
      whileTap={disabled || loading ? undefined : { scale: 0.98 }}
      className={cx(
        'inline-flex items-center justify-center gap-2 rounded-control px-4 py-2.5 text-sm transition-colors duration-150',
        'disabled:cursor-not-allowed disabled:opacity-50',
        styles[variant],
        className,
      )}
      disabled={disabled || loading}
      {...props}
    >
      {loading && <Spinner />}
      {children}
    </motion.button>
  )
}

export function Spinner({ className }) {
  return (
    <motion.span
      aria-hidden
      className={cx('inline-block size-4 rounded-full border-2 border-current border-t-transparent', className)}
      animate={{ rotate: 360 }}
      transition={{ repeat: Infinity, duration: 0.8, ease: 'linear' }}
    />
  )
}

export function Field({ label, hint, error, type = 'text', className, ...props }) {
  const id = useId()
  return (
    <div className={cx('flex flex-col gap-1.5', className)}>
      <label htmlFor={id} className="font-mono text-xs tracking-wide text-muted uppercase">
        {label}
      </label>
      <input
        id={id}
        type={type}
        aria-invalid={Boolean(error)}
        aria-describedby={error || hint ? `${id}-msg` : undefined}
        className={cx(
          'rounded-control border bg-shelf px-3.5 py-2.5 text-sm text-signal placeholder:text-placeholder transition',
          'focus:bg-card focus:outline-none focus:ring-2',
          error
            ? 'border-danger/70 focus:border-danger focus:ring-red-500/20'
            : 'border-line focus:border-indigo focus:ring-indigo/20',
        )}
        {...props}
      />
      {(error || hint) && (
        <motion.p
          id={`${id}-msg`}
          initial={{ opacity: 0, y: -4 }}
          animate={{ opacity: 1, y: 0 }}
          className={cx('text-xs', error ? 'text-danger' : 'text-placeholder')}
        >
          {error || hint}
        </motion.p>
      )}
    </div>
  )
}

export function Card({ className, children, ...props }) {
  return (
    <div className={cx('rounded-panel border border-line bg-card', className)} {...props}>
      {children}
    </div>
  )
}

const TONES = {
  active: 'bg-cyan/10 text-cyan border-cyan/25',
  success: 'bg-emerald-400/10 text-success border-emerald-400/25',
  warning: 'bg-amber-400/10 text-warning border-amber-400/25',
  error: 'bg-red-500/10 text-danger border-red-500/25',
  neutral: 'bg-shelf text-violet border-line',
}

export function Pill({ tone = 'neutral', pulse = false, children, className }) {
  return (
    <span
      className={cx(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[11px] font-medium tracking-wider uppercase',
        TONES[tone],
        className,
      )}
    >
      <span className="relative flex size-1.5">
        {pulse && <span className="absolute inline-flex size-full animate-ping rounded-full bg-current opacity-60" />}
        <span className="relative inline-flex size-1.5 rounded-full bg-current" />
      </span>
      {children}
    </span>
  )
}

/** Animated audio bars: moving while `active`, flat otherwise. */
export function Waveform({ active = true, bars = 28, className }) {
  const heights = Array.from({ length: bars }, (_, i) => 0.25 + 0.75 * Math.abs(Math.sin(i * 1.7) * Math.cos(i * 0.6)))
  return (
    <div className={cx('flex h-12 items-center gap-[3px]', className)} aria-hidden>
      {heights.map((h, i) => (
        <motion.span
          key={i}
          className="w-[3px] rounded-[2px]"
          style={{ background: `linear-gradient(to top, #6366f1, #38bdf8)` }}
          initial={{ height: '15%' }}
          animate={active ? { height: [`${h * 30}%`, `${h * 100}%`, `${h * 45}%`] } : { height: '12%' }}
          transition={
            active
              ? { duration: 1.1 + (i % 5) * 0.12, repeat: Infinity, repeatType: 'mirror', ease: 'easeInOut', delay: i * 0.03 }
              : { duration: 0.4 }
          }
        />
      ))}
    </div>
  )
}

export function Logo({ className }) {
  return (
    <span className={cx('flex items-center gap-2.5', className)}>
      <span className="grid size-8 place-items-center rounded-control bg-indigo/15 ring-1 ring-indigo/40">
        <svg viewBox="0 0 24 24" className="size-5" fill="none" aria-hidden>
          <path d="M4 12h2M8 8v8M12 4v16M16 8v8M20 11v2" stroke="url(#lg)" strokeWidth="2" strokeLinecap="round" />
          <defs>
            <linearGradient id="lg" x1="4" y1="4" x2="20" y2="20">
              <stop stopColor="#818cf8" />
              <stop offset="1" stopColor="#38bdf8" />
            </linearGradient>
          </defs>
        </svg>
      </span>
      <span className="font-display text-lg font-bold tracking-tight text-signal">
        DevOps<span className="text-violet">-ibs</span>
      </span>
    </span>
  )
}

export function PageTransition({ children, className }) {
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -8 }}
      transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
    >
      {children}
    </motion.div>
  )
}

export function Alert({ tone = 'error', children }) {
  const styles = {
    error: 'border-red-500/30 bg-red-500/10 text-red-200',
    info: 'border-cyan/25 bg-cyan/10 text-sky-100',
    warning: 'border-amber-400/30 bg-amber-400/10 text-amber-100',
  }
  return (
    <motion.div
      role={tone === 'error' ? 'alert' : 'status'}
      initial={{ opacity: 0, height: 0 }}
      animate={{ opacity: 1, height: 'auto' }}
      exit={{ opacity: 0, height: 0 }}
      className={cx('overflow-hidden rounded-control border px-3.5 py-2.5 text-sm', styles[tone])}
    >
      {children}
    </motion.div>
  )
}
