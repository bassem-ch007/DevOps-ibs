import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { jobsApi } from '../api/client'
import { useAuth } from '../auth/AuthContext'
import { useToast } from '../components/Toasts'
import { Alert, Button, Card, Pill, Spinner } from '../components/ui'
import {
  ACCEPT_ATTRIBUTE,
  RENDER_TYPES,
  describeJob,
  forgetJob,
  formatBytes,
  isFinal,
  loadRecentJobs,
  rememberJob,
  renderTypeTitle,
  timeAgo,
  uploadErrorMessage,
  validateAudioFile,
} from '../lib/jobs'

export default function DashboardPage() {
  const { user } = useAuth()
  return (
    <div className="grid gap-8 lg:grid-cols-[1.35fr_1fr]">
      <section className="flex flex-col gap-6">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">New recording</h1>
          <p className="mt-2 text-sm text-muted">
            Upload an English recording. The finished document is emailed to{' '}
            <span className="font-mono text-violet">{user?.email}</span>.
          </p>
        </div>
        <UploadPanel />
      </section>
      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-semibold">Recent recordings</h2>
        <RecentJobs />
      </section>
    </div>
  )
}

function UploadPanel() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const { notify } = useToast()
  const inputRef = useRef(null)
  const uploadRef = useRef(null)
  const [file, setFile] = useState(null)
  const [renderType, setRenderType] = useState('course')
  const [dragging, setDragging] = useState(false)
  const [error, setError] = useState(null)
  const [phase, setPhase] = useState('idle') // idle | uploading | processing
  const [progress, setProgress] = useState(0)

  const busy = phase !== 'idle'

  const choose = (candidate) => {
    setError(null)
    const problem = validateAudioFile(candidate)
    if (problem) {
      setFile(null)
      setError(problem)
      return
    }
    setFile(candidate)
  }

  const onDrop = (event) => {
    event.preventDefault()
    setDragging(false)
    if (busy) return
    const dropped = event.dataTransfer.files
    if (dropped.length > 1) return setError('Drop one file at a time.')
    choose(dropped[0])
  }

  const submit = async () => {
    if (!file || busy) return
    const problem = validateAudioFile(file)
    if (problem) return setError(problem)
    setError(null)
    setPhase('uploading')
    setProgress(0)
    const upload = jobsApi.submit(file, renderType, {
      onProgress: setProgress,
      onUploaded: () => setPhase('processing'),
    })
    uploadRef.current = upload
    try {
      const accepted = await upload
      rememberJob(user.id, {
        id: accepted.job_id,
        fileName: file.name,
        size: file.size,
        renderType,
        createdAt: new Date().toISOString(),
      })
      notify('Recording received. We are on it.', 'success')
      navigate(`/jobs/${accepted.job_id}`)
    } catch (err) {
      if (err.status === -1) notify('Upload cancelled.', 'info')
      else if (err.status !== 401) setError(uploadErrorMessage(err))
      setPhase('idle')
    } finally {
      uploadRef.current = null
    }
  }

  useEffect(() => () => uploadRef.current?.cancel(), [])

  return (
    <Card className="flex flex-col gap-6 p-6 md:p-7">
      <motion.div
        role="button"
        tabIndex={0}
        aria-label="Choose an audio file"
        onClick={() => !busy && inputRef.current?.click()}
        onKeyDown={(event) => (event.key === 'Enter' || event.key === ' ') && !busy && inputRef.current?.click()}
        onDragOver={(event) => {
          event.preventDefault()
          if (!busy) setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        animate={{
          borderColor: dragging ? '#6366f1' : file ? '#334155' : '#1e293b',
          backgroundColor: dragging ? 'rgba(99,102,241,0.08)' : 'rgba(15,23,42,1)',
          scale: dragging ? 1.01 : 1,
        }}
        transition={{ duration: 0.2 }}
        className={`relative flex min-h-48 cursor-pointer flex-col items-center justify-center gap-3 rounded-panel border border-dashed px-6 py-8 text-center ${busy ? 'cursor-not-allowed opacity-70' : ''}`}
      >
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPT_ATTRIBUTE}
          className="hidden"
          onChange={(event) => {
            choose(event.target.files?.[0])
            event.target.value = ''
          }}
        />
        <AnimatePresence mode="wait">
          {file ? (
            <motion.div key="file" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} className="flex flex-col items-center gap-2">
              <FileGlyph />
              <span className="max-w-full truncate font-medium text-signal" title={file.name}>
                {file.name}
              </span>
              <span className="font-mono text-xs text-muted tabular">{formatBytes(file.size)}</span>
              {!busy && (
                <button
                  type="button"
                  onClick={(event) => {
                    event.stopPropagation()
                    setFile(null)
                  }}
                  className="mt-1 text-xs text-muted underline-offset-4 transition hover:text-cyan hover:underline"
                >
                  Choose another file
                </button>
              )}
            </motion.div>
          ) : (
            <motion.div key="empty" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -6 }} className="flex flex-col items-center gap-2">
              <motion.div animate={{ y: dragging ? -4 : 0 }}>
                <UploadGlyph />
              </motion.div>
              <span className="font-medium text-signal">{dragging ? 'Drop it here' : 'Drag and drop your recording'}</span>
              <span className="text-sm text-muted">
                or <span className="text-violet">browse your files</span>
              </span>
              <span className="mt-1 font-mono text-[11px] tracking-wider text-placeholder uppercase">
                mp3 · wav · m4a · flac · max 24 MB · English
              </span>
            </motion.div>
          )}
        </AnimatePresence>
      </motion.div>

      <fieldset className="flex flex-col gap-3" disabled={busy}>
        <legend className="mb-3 font-mono text-xs tracking-wide text-muted uppercase">What should we write?</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          {RENDER_TYPES.map((type) => {
            const selected = renderType === type.value
            return (
              <motion.label
                key={type.value}
                whileHover={busy ? undefined : { y: -2 }}
                className={`relative flex cursor-pointer flex-col gap-1.5 rounded-control border p-4 transition-colors ${
                  selected ? 'border-indigo bg-indigo/10 shadow-glow' : 'border-line bg-shelf hover:border-line-strong'
                }`}
              >
                <input
                  type="radio"
                  name="render_type"
                  value={type.value}
                  checked={selected}
                  onChange={() => setRenderType(type.value)}
                  className="sr-only"
                />
                <span className="flex items-center justify-between">
                  <span className="font-display font-semibold text-signal">{type.title}</span>
                  <span className={`grid size-4 place-items-center rounded-full border ${selected ? 'border-indigo bg-indigo' : 'border-line-strong'}`}>
                    {selected && <motion.span layoutId="radio-dot" className="size-1.5 rounded-full bg-signal" />}
                  </span>
                </span>
                <span className="text-xs leading-5 text-muted">{type.description}</span>
              </motion.label>
            )
          })}
        </div>
      </fieldset>

      <AnimatePresence>{error && <Alert>{error}</Alert>}</AnimatePresence>

      <AnimatePresence mode="wait">
        {busy ? (
          <motion.div key="progress" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="flex flex-col gap-3">
            <div className="flex items-center justify-between text-sm">
              <span className="flex items-center gap-2 text-body">
                <Spinner className="text-cyan" />
                {phase === 'uploading' ? 'Uploading' : 'Checking and converting your audio'}
              </span>
              <span className="font-mono text-xs text-muted tabular">
                {phase === 'uploading' ? `${Math.round(progress * 100)}%` : ''}
              </span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-raised">
              {phase === 'uploading' ? (
                <motion.div
                  className="h-full rounded-full"
                  style={{ background: 'linear-gradient(90deg,#6366f1,#38bdf8)', boxShadow: '0 0 12px 2px rgba(56,189,248,0.5)' }}
                  animate={{ width: `${Math.max(2, progress * 100)}%` }}
                  transition={{ ease: 'easeOut', duration: 0.3 }}
                />
              ) : (
                <motion.div
                  className="h-full w-1/3 rounded-full"
                  style={{ background: 'linear-gradient(90deg,transparent,#38bdf8,transparent)' }}
                  animate={{ x: ['-100%', '300%'] }}
                  transition={{ repeat: Infinity, duration: 1.2, ease: 'easeInOut' }}
                />
              )}
            </div>
            {phase === 'uploading' && (
              <Button variant="secondary" onClick={() => uploadRef.current?.cancel()} className="self-start">
                Cancel upload
              </Button>
            )}
          </motion.div>
        ) : (
          <motion.div key="submit" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
            <Button onClick={submit} disabled={!file} className="w-full py-3 text-base">
              Create my {renderType === 'course' ? 'course notes' : 'discussion summary'}
            </Button>
          </motion.div>
        )}
      </AnimatePresence>
    </Card>
  )
}

function RecentJobs() {
  const { user } = useAuth()
  const [items, setItems] = useState(() => loadRecentJobs(user.id))

  const remove = (jobId) => {
    forgetJob(user.id, jobId)
    setItems(loadRecentJobs(user.id))
  }

  if (!items.length) {
    return (
      <Card className="flex flex-col items-center gap-2 p-8 text-center">
        <span className="font-mono text-xs tracking-wider text-placeholder uppercase">No recordings yet</span>
        <p className="text-sm text-muted">Your uploads on this device appear here so you can follow them.</p>
      </Card>
    )
  }
  return (
    <motion.ul layout className="flex flex-col gap-2.5">
      <AnimatePresence initial={false}>
        {items.map((item, index) => (
          <JobRow key={item.id} item={item} index={index} onGone={() => remove(item.id)} />
        ))}
      </AnimatePresence>
    </motion.ul>
  )
}

function JobRow({ item, index, onGone }) {
  const { user } = useAuth()
  const [job, setJob] = useState(null)

  useEffect(() => {
    let stop = false
    let timer
    const load = async () => {
      try {
        const next = await jobsApi.get(item.id)
        if (stop) return
        setJob(next)
        if (!isFinal(next)) timer = setTimeout(load, 5000)
      } catch (err) {
        if (stop) return
        if (err.status === 404) onGone()
        else if (err.status !== 401) timer = setTimeout(load, 15000)
      }
    }
    load()
    return () => {
      stop = true
      clearTimeout(timer)
    }
    // onGone only changes identity, not meaning
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [item.id])

  const view = job ? describeJob(job, user.email) : null
  return (
    <motion.li
      layout
      initial={{ opacity: 0, x: 12 }}
      animate={{ opacity: 1, x: 0, transition: { delay: index * 0.04 } }}
      exit={{ opacity: 0, x: -12 }}
    >
      <Link
        to={`/jobs/${item.id}`}
        className="flex items-center gap-4 rounded-control border border-line bg-card px-4 py-3 transition hover:border-line-strong hover:bg-raised hover:shadow-glow"
      >
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-signal" title={item.fileName}>
            {item.fileName}
          </p>
          <p className="mt-0.5 font-mono text-[11px] text-muted">
            {renderTypeTitle(item.renderType)} · {timeAgo(item.createdAt)}
          </p>
        </div>
        {view ? (
          <Pill tone={view.tone} pulse={view.tone === 'active'}>
            {view.badge}
          </Pill>
        ) : (
          <Spinner className="text-muted" />
        )}
      </Link>
    </motion.li>
  )
}

function UploadGlyph() {
  return (
    <svg viewBox="0 0 48 48" className="size-12" fill="none" aria-hidden>
      <rect x="4" y="4" width="40" height="40" rx="12" fill="rgba(99,102,241,0.12)" stroke="rgba(129,140,248,0.4)" />
      <path d="M24 31V17m0 0-6 6m6-6 6 6" stroke="#818cf8" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

function FileGlyph() {
  return (
    <svg viewBox="0 0 48 48" className="size-12" fill="none" aria-hidden>
      <rect x="4" y="4" width="40" height="40" rx="12" fill="rgba(56,189,248,0.1)" stroke="rgba(56,189,248,0.35)" />
      <path d="M15 24h2m3-5v10m4-13v16m4-11v6m4-3h1" stroke="#38bdf8" strokeWidth="2.2" strokeLinecap="round" />
    </svg>
  )
}
