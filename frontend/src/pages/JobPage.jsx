import { AnimatePresence, motion } from 'motion/react'
import { useEffect } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { useJobPolling } from '../hooks/useJobPolling'
import { Card, Pill, Spinner, Waveform } from '../components/ui'
import { STEPS, describeJob, forgetJob, formatBytes, isFinal, loadRecentJobs, renderTypeTitle, timeAgo } from '../lib/jobs'

export default function JobPage() {
  const { jobId } = useParams()
  const { user } = useAuth()
  const { job, error, stalled } = useJobPolling(jobId)
  const local = loadRecentJobs(user.id).find((item) => item.id === jobId)

  useEffect(() => {
    if (error?.status === 404) forgetJob(user.id, jobId)
  }, [error, jobId, user.id])

  if (error?.status === 404 || error?.status === 422) {
    return (
      <Card className="mx-auto mt-6 flex max-w-lg flex-col items-center gap-4 p-8 text-center">
        <h1 className="text-xl font-semibold">Recording not found</h1>
        <p className="text-sm text-muted">It does not exist or belongs to another account.</p>
        <BackLink />
      </Card>
    )
  }

  if (!job) {
    return (
      <div className="flex justify-center pt-16 text-muted">
        <Spinner className="size-6 text-indigo" />
      </div>
    )
  }

  const view = describeJob(job, user.email)
  const final = isFinal(job)
  const working = !final

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="font-mono text-xs tracking-wide text-muted uppercase">{renderTypeTitle(job.render_type)}</p>
          <h1 className="mt-1 truncate text-2xl font-semibold tracking-tight md:text-3xl" title={local?.fileName}>
            {local?.fileName ?? 'Your recording'}
          </h1>
        </div>
        <Pill tone={view.tone} pulse={working}>
          {view.badge}
        </Pill>
      </div>

      <Card className="relative overflow-hidden p-6 md:p-8">
        {working && (
          <motion.div
            aria-hidden
            className="pointer-events-none absolute inset-x-0 top-0 h-px"
            style={{ background: 'linear-gradient(90deg,transparent,#38bdf8,transparent)' }}
            animate={{ opacity: [0.2, 1, 0.2] }}
            transition={{ repeat: Infinity, duration: 2 }}
          />
        )}
        <Stepper current={view.step} tone={view.tone} />

        <div className="mt-8 flex flex-col items-center gap-5 text-center">
          <AnimatePresence mode="wait">
            <motion.div
              key={view.title}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              transition={{ duration: 0.25 }}
              className="flex flex-col items-center gap-2"
            >
              {view.tone === 'success' ? <SuccessMark /> : <Waveform active={working} bars={36} className="h-14" />}
              <h2 className="mt-2 text-xl font-semibold">{view.title}</h2>
              <p className="max-w-lg text-sm leading-6 text-muted" role="status">
                {view.message}
              </p>
            </motion.div>
          </AnimatePresence>
          {stalled && (
            <p className="text-xs text-warning">
              This is taking longer than usual. You can close this page: the email will still arrive when processing ends.
            </p>
          )}
          {working && !stalled && (
            <p className="font-mono text-[11px] tracking-wider text-placeholder uppercase">
              You can close this page, we will email you
            </p>
          )}
        </div>
      </Card>

      <Card className="grid gap-4 p-5 sm:grid-cols-3">
        <Detail label="Submitted" value={timeAgo(job.created_at)} />
        <Detail label="Type" value={renderTypeTitle(job.render_type)} />
        <Detail label="File size" value={local?.size ? formatBytes(local.size) : '—'} />
      </Card>

      <AnimatePresence>
        {final && (
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="flex justify-center">
            <Link
              to="/app"
              className="rounded-control bg-indigo px-5 py-3 text-sm font-semibold text-signal transition hover:bg-indigo-hover hover:shadow-glow-strong"
            >
              Upload another recording
            </Link>
          </motion.div>
        )}
      </AnimatePresence>
      {!final && <BackLink />}
    </div>
  )
}

function Stepper({ current, tone }) {
  const failed = tone === 'error'
  return (
    <ol className="grid grid-cols-4 gap-2">
      {STEPS.map((step, index) => {
        const done = index < current
        const active = index === current
        const isFailedStep = failed && active
        const color = isFailedStep ? '#f87171' : done ? '#6366f1' : active ? '#38bdf8' : '#334155'
        return (
          <li key={step.key} className="flex flex-col gap-2.5">
            <div className="relative h-1.5 overflow-hidden rounded-full bg-raised">
              <motion.div
                className="absolute inset-y-0 left-0 rounded-full"
                initial={false}
                animate={{ width: done ? '100%' : active ? (isFailedStep ? '100%' : '55%') : '0%', backgroundColor: color }}
                transition={{ duration: 0.6, ease: 'easeOut' }}
                style={active && !isFailedStep ? { boxShadow: '0 0 12px 2px rgba(56,189,248,0.5)' } : undefined}
              />
              {active && !isFailedStep && (
                <motion.div
                  className="absolute inset-y-0 w-1/4 rounded-full bg-white/30"
                  animate={{ x: ['-100%', '400%'] }}
                  transition={{ repeat: Infinity, duration: 1.6, ease: 'easeInOut' }}
                />
              )}
            </div>
            <span
              className={`font-mono text-[11px] tracking-wide uppercase transition-colors ${
                isFailedStep ? 'text-danger' : done ? 'text-violet' : active ? 'text-cyan' : 'text-placeholder'
              }`}
            >
              {step.label}
            </span>
          </li>
        )
      })}
    </ol>
  )
}

function SuccessMark() {
  return (
    <motion.svg viewBox="0 0 56 56" className="size-14" fill="none" aria-hidden>
      <motion.circle
        cx="28"
        cy="28"
        r="25"
        stroke="#34d399"
        strokeWidth="2"
        initial={{ pathLength: 0, opacity: 0 }}
        animate={{ pathLength: 1, opacity: 1 }}
        transition={{ duration: 0.6 }}
      />
      <motion.path
        d="M18 29l7 7 13-15"
        stroke="#34d399"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
        initial={{ pathLength: 0 }}
        animate={{ pathLength: 1 }}
        transition={{ duration: 0.4, delay: 0.5 }}
      />
    </motion.svg>
  )
}

function Detail({ label, value }) {
  return (
    <div>
      <p className="font-mono text-[11px] tracking-wider text-placeholder uppercase">{label}</p>
      <p className="mt-1 text-sm text-signal tabular">{value}</p>
    </div>
  )
}

function BackLink() {
  return (
    <Link to="/app" className="self-center text-sm text-muted transition hover:text-cyan">
      Back to my recordings
    </Link>
  )
}
